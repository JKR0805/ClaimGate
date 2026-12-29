"""Injected failures. The point of each: never a wrong or second payment, and never stuck."""

import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from claimgate.errors import LedgerError
from claimgate.policy.engine import authorize_review
from claimgate.serve.bundle import Active
from fakes import make_receipt
from service_kit import BAD_SUM, AnyReader, Kit, make_bundle


class Crash(BaseException):
    """Like a power cut: no handler for ordinary errors sees it."""


def crash_at(kit: Kit, point: int) -> list[str]:
    """Crash after the write number `point`. Covers the store and the ledger."""
    seen: list[str] = []

    def wrap(owner: Any, name: str) -> None:
        real: Callable[..., Any] = getattr(owner, name)

        def write(*args: Any, **kwargs: Any) -> Any:
            result = real(*args, **kwargs)
            seen.append(name)
            if len(seen) == point:
                raise Crash
            return result

        setattr(owner, name, write)

    for name in ("add_attempt", "move"):
        wrap(kit.store, name)
    for name in ("record", "pay"):
        wrap(kit.ledger, name)
    return seen


def test_a_good_claim_is_paid(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    kit.finish()
    assert kit.state() == ("paid", 40_000)
    assert [(p.claim_id, p.amount, p.payee_account) for p in kit.ledger.payments()] == [
        ("CLM-1", 40_000, "ACC-TEST-0001")]


POINTS = ["add_attempt", "move", "move", "record", "pay", "move"]


@pytest.mark.parametrize("point", range(1, len(POINTS) + 1))
def test_a_crash_after_any_write_pays_exactly_once(tmp_path: Path, point: int) -> None:
    kit = Kit(tmp_path)
    kit.send()
    seen = crash_at(kit, point)
    with pytest.raises(Crash):
        kit.finish()
    assert seen == POINTS[:point]
    kit.close()
    kit = Kit(tmp_path)
    kit.worker.recover()
    kit.finish()
    assert kit.state() == ("paid", 40_000) and len(kit.ledger.payments()) == 1


def test_a_restart_does_not_read_or_choose_again(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    crash_at(kit, 3)  # just after the reading was saved
    with pytest.raises(Crash):
        kit.finish()
    kit.close()
    kit = Kit(tmp_path, reads=make_receipt(total="1"))
    kit.active = Active(stable="new", candidate="stable", mode="partial", share=0.0001)
    kit.finish()
    row = kit.store.get("CLM-1")
    assert kit.reader.calls == 0 and kit.state() == ("paid", 40_000)
    assert row and row.bundle_id == "stable"


def test_the_third_failure_gives_review(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=RuntimeError("no memory"))
    kit.send()
    kit.finish()
    assert kit.reader.calls == 3 and kit.state() == ("review", 0)
    assert kit.rules() == ["ATTEMPTS"] and kit.ledger.payments() == []


def test_crashes_count_as_attempts(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=Crash())
    kit.send()
    for _ in range(3):
        with pytest.raises(Crash):
            kit.worker.run_once()
    kit.finish()
    assert kit.reader.calls == 3 and kit.state() == ("review", 0)


def test_a_paid_claim_is_never_sent_to_review_by_failures(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    crash_at(kit, 5)  # after the payment, before the state
    with pytest.raises(Crash):
        kit.finish()
    kit.close()
    kit = Kit(tmp_path)
    for _ in range(5):
        kit.store.add_attempt("CLM-1")
    kit.finish()
    assert kit.state() == ("paid", 40_000)


def test_recovery_notes_a_payment_a_reviewer_made_before_a_crash(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM)
    kit.send()
    kit.finish()
    row = kit.store.get("CLM-1")
    assert row and row.state == "review"
    approval = authorize_review(row.claim, 30_000, "rev")
    kit.ledger.record(approval)
    kit.ledger.pay(approval)
    kit.worker.recover()
    row = kit.store.get("CLM-1")
    assert row and (row.state, row.amount_paid, row.decided_by) == ("paid", 30_000, "human")


def test_a_ledger_that_fails_gives_review(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    kit = Kit(tmp_path)

    def broken(_: object) -> None:
        raise LedgerError("disk full")

    monkeypatch.setattr(kit.ledger, "pay", broken)
    kit.send()
    kit.finish()
    assert kit.state() == ("review", 0) and kit.ledger.payments() == []


# Duplicates between claims sent to the service


@pytest.mark.parametrize("first_waits", [False, True])
def test_the_same_photo_is_not_paid_twice(tmp_path: Path, first_waits: bool) -> None:
    kit = Kit(tmp_path)
    kit.send("CLM-1", payee_account="OTHER" if first_waits else "ACC-TEST-0001")
    kit.send("CLM-2", photo="CLM-1")
    kit.send("CLM-3", photo="CLM-1", employee_id="EMP-0002", employee_account="ACC-TEST-0002",
             payee_account="ACC-TEST-0002")
    kit.finish()
    assert kit.state("CLM-1")[0] == ("review" if first_waits else "paid")
    assert kit.state("CLM-2") == ("rejected", 0)
    assert kit.state("CLM-3") == ("review", 0)  # says nothing about the other employee's claim
    row = kit.store.get("CLM-3")
    assert row and {f.reason for f in row.flags} == {"possible match, needs review"}
    assert len(kit.ledger.payments()) == (0 if first_waits else 1)


def test_a_new_photo_of_the_same_receipt_needs_review(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send("CLM-1")
    kit.send("CLM-2")
    kit.finish()
    assert kit.state("CLM-2") == ("review", 0) and "R03b" in kit.rules("CLM-2")


# The strong model


def test_escalates_and_uses_the_name_only_the_server_knows(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM, strong={"receipt-7": make_receipt()})
    kit.send()
    kit.known("CLM-1", "receipt-7")
    kit.finish()
    assert kit.strong.names == ["receipt-7"] and kit.state() == ("paid", 40_000)
    assert kit.budget.left() == pytest.approx(0.99)


def test_a_claimant_cannot_borrow_a_stored_answer_by_file_name(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM, strong={"receipt-7": make_receipt()})
    kit.send("receipt-7")  # the photo itself is unknown to the server
    kit.finish()
    assert kit.strong.names == [None] and kit.state("receipt-7") == ("review", 0)
    assert kit.breaker.state == "closed" and kit.budget.left() == 1.0


def test_failures_open_breaker_and_spent_budget_all_give_review(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM, strong={"x": ConnectionError("down")}, limit=0.65)
    for i in range(7):
        kit.send(f"CLM-{i}")
        kit.known(f"CLM-{i}", "x")
        kit.finish()
        assert kit.state(f"CLM-{i}") == ("review", 0)
        assert kit.rules(f"CLM-{i}") == ["ROUTE"]
    assert len(kit.strong.names) == 5 and kit.breaker.state == "open"
    kit.clock.now = 100
    for i in (7, 8):  # one trial is still affordable, the next is not
        kit.send(f"CLM-{i}")
        kit.known(f"CLM-{i}", "x")
        kit.finish()
        kit.clock.now += 100
        assert kit.state(f"CLM-{i}") == ("review", 0)
    assert len(kit.strong.names) == 6 and kit.ledger.payments() == []


def test_a_strong_model_that_hangs_gives_review(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM, timeout=0.05)

    def slow(name: str | None, path: Path) -> Any:
        time.sleep(0.4)

    kit.worker.strong = slow
    kit.send()
    kit.finish()
    assert kit.state() == ("review", 0) and kit.budget.left() == pytest.approx(0.9)


def test_a_photo_changed_on_disk_is_not_read(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    (tmp_path / "CLM-1.png").write_bytes(b"other")
    kit.finish()
    assert kit.reader.calls == 0 and kit.state() == ("review", 0)


# Bundles


def test_shadow_is_logged_and_never_pays(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=BAD_SUM, strong={"x": make_receipt()})
    kit.bundles["stable"] = make_bundle(strong=False)  # would review; the candidate would pay
    kit.active = Active(stable="stable", candidate="new", mode="shadow")
    kit.send()
    kit.known("CLM-1", "x")
    kit.finish()
    assert kit.state() == ("review", 0) and kit.ledger.payments() == []
    assert kit.store.shadow_results() == [("CLM-1", "new", "paid", 40_000)]
    assert kit.reader.calls == 1  # the same small model isn't run twice


def test_a_shadow_that_fails_changes_nothing(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.active = Active(stable="stable", candidate="gone", mode="shadow")
    kit.send()
    kit.finish()
    row = kit.store.get("CLM-1")
    assert kit.state() == ("paid", 40_000) and row and row.attempts == 1
    assert kit.store.shadow_results() == []


def test_partial_release_decides_with_the_candidate(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.active = Active(stable="stable", candidate="new", mode="partial", share=1.0)
    kit.send()
    kit.finish()
    row = kit.store.get("CLM-1")
    assert row and row.bundle_id == "new" and kit.state() == ("paid", 40_000)


def test_a_withdrawn_bundle_sends_its_open_claims_to_a_person(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.active = Active(stable="stable", candidate="new", mode="partial", share=1.0)
    kit.send()
    crash_at(kit, 3)
    with pytest.raises(Crash):
        kit.finish()
    kit.close()
    kit = Kit(tmp_path)
    kit.finish()
    assert kit.state() == ("review", 0) and kit.rules() == ["BUNDLE"]


def test_an_answer_from_another_model_is_refused(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.reader = AnyReader(make_receipt())
    kit.reader.method = "fake:other"
    kit.send()
    kit.finish()
    assert kit.state() == ("review", 0)
