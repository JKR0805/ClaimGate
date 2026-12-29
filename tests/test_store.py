from pathlib import Path

import pytest

from claimgate.errors import ServiceError
from claimgate.serve.store import ClaimRequest
from fakes import make_past, make_receipt
from service_kit import Kit


def test_a_repeated_key_returns_the_first_claim(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send("CLM-1")
    row = kit.store.get("CLM-1")
    assert row
    again = kit.store.add(row.claim.model_copy(update={"claim_id": "CLM-2"}), "key-CLM-1")
    assert again == "CLM-1" and kit.store.get("CLM-2") is None


def test_a_state_changes_only_from_the_expected_one(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    kit.store.move("CLM-1", "received", "extracting", bundle_id="stable")
    with pytest.raises(ServiceError):
        kit.store.move("CLM-1", "received", "paid", amount_paid=5)
    assert kit.state() == ("extracting", 0)


def test_oldest_unfinished_claim_first_also_after_a_restart(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send("CLM-9")
    kit.send("CLM-1")
    kit.store.move("CLM-9", "received", "extracting")
    kit.close()
    found = Kit(tmp_path).store.next_unfinished()
    assert found and (found.claim_id, found.state) == ("CLM-9", "extracting")


def test_history_holds_earlier_claims_of_everyone_but_none_the_rules_rejected(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.store.add_past(make_past())
    kit.send("CLM-1", employee_id="EMP-0002")
    kit.send("CLM-2")
    kit.send("CLM-3")
    kit.send("CLM-4")
    kit.store.move("CLM-1", "received", "review")
    kit.store.move("CLM-2", "received", "rejected", decided_by="engine")
    row = kit.store.get("CLM-3")
    assert row
    history = kit.store.with_history(row).history
    assert [p.claim_id for p in history] == ["PAST-1", "CLM-1"]
    assert history[1].employee_id == "EMP-0002" and history[1].total == 40_000


def test_history_uses_what_was_read_from_the_receipt(tmp_path: Path) -> None:
    kit = Kit(tmp_path, reads=make_receipt(total="40.000", tax="0"))
    kit.send("CLM-1", claimed_amount=25_000)
    kit.finish()
    kit.send("CLM-2")
    row = kit.store.get("CLM-2")
    assert row and kit.store.with_history(row).history[0].total == 40_000


@pytest.mark.parametrize("change", [
    {"policy": {"cap": 1}}, {"employee_account": "x"}, {"history": []}, {"claimed_amount": 0},
    {"claimed_amount": "5"}, {"claimed_amount": 1.5}, {"claimed_amount": True}, {"items": []},
    {"claimed_amount": 10**13}, {"note": "x" * 2001},
])
def test_a_request_cannot_bring_its_own_policy_or_odd_amounts(change: dict[str, object]) -> None:
    good = {"employee_id": "E", "payee_account": "A", "claimed_amount": 5,
            "items": [{"name": "x", "price": 5}]}
    ClaimRequest.model_validate(good)
    with pytest.raises(ValueError):
        ClaimRequest.model_validate(good | change)
