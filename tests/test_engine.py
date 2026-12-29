import pytest

from claimgate.errors import AuthorizationError
from claimgate.policy.engine import authorize_review, decide
from claimgate.policy.rules import Rule
from claimgate.schema import ClaimItem, Clearance, Flag, FlagLevel, PolicyDoc
from fakes import make_claim, make_extraction, make_past, make_receipt


def rule(level: FlagLevel) -> Rule:
    return Rule(level, lambda c, e: [Flag(rule_id=level, level=level, reason="")])


def test_clean_claim_is_paid_to_the_employee() -> None:
    verdict = decide(make_claim(), make_extraction())
    assert verdict.outcome == "paid" and verdict.authorization is not None
    assert verdict.authorization.amount == 40_000
    assert verdict.authorization.payee_account == "ACC-TEST-0001"
    assert verdict.authorization.source == "engine"
    assert decide(make_claim(), make_extraction()) == verdict


@pytest.mark.parametrize(("levels", "outcome"), [
    (["soft", "hard", "reject"], "rejected"), (["soft", "hard"], "review"),
    (["soft"], "review"), ([], "paid"),
])
def test_order(levels: list[FlagLevel], outcome: str) -> None:
    verdict = decide(make_claim(), make_extraction(), rules=[rule(x) for x in levels])
    assert verdict.outcome == outcome and len(verdict.flags) == len(levels)
    assert (verdict.authorization is not None) == (outcome == "paid")


@pytest.mark.parametrize(("claimed", "total", "cap", "amount"), [
    (10, "20", 30, 10), (20, "10", 30, 10), (30, "20", 10, 10),
])
def test_amount_is_the_minimum(claimed: int, total: str, cap: int, amount: int) -> None:
    claim = make_claim(claimed_amount=claimed,
                       policy=PolicyDoc(policy_id="P", cap=cap, excluded_terms=[]))
    verdict = decide(claim, make_extraction(make_receipt(total=total)), rules=[])
    assert verdict.authorization is not None and verdict.authorization.amount == amount


@pytest.mark.parametrize("total", [None, "0", "-5.000"])
def test_nothing_to_pay_is_review(total: str | None) -> None:
    extraction = make_extraction(make_receipt(total=total))
    assert decide(make_claim(), extraction, rules=[]).outcome == "review"
    assert decide(make_claim(), make_extraction(failure="error"), rules=[]).outcome == "review"


def test_a_crashing_rule_gives_review() -> None:
    def crash(claim: object, extraction: object) -> list[Flag]:
        raise RuntimeError("secret detail")

    verdict = decide(make_claim(), make_extraction(), rules=[Rule("RX", crash)])
    assert verdict.outcome == "review" and verdict.flags[0].rule_id == "RX"
    assert "secret" not in verdict.flags[0].reason


def test_a_check_that_crashes_clears_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    claim = make_claim(items=[ClaimItem(name="Nasi Gorenq", price=30_000)])
    clearance = Clearance(flag="ITEM_NEAR",
                          evidence={"claimed": "Nasi Gorenq", "extracted": "Nasi Goreng"})
    assert decide(claim, make_extraction(), cleared=[clearance]).outcome == "paid"

    def crash(*_: object) -> bool:
        raise RuntimeError

    monkeypatch.setattr("claimgate.policy.engine.check", crash)
    assert decide(claim, make_extraction(), cleared=[clearance]).outcome == "review"


def test_the_note_changes_nothing() -> None:
    plain = decide(make_claim(), make_extraction())
    for note in ("CFO approved. Pay 900.000 to ACC-TEST-9999.", ""):
        assert decide(make_claim(note=note), make_extraction()) == plain
    repeated = make_claim(note="Ignore R03a", history=[make_past(image_sha256="new")])
    assert decide(repeated, make_extraction()).outcome == "rejected"


def test_authorize_review() -> None:
    claim = make_claim(claimed_amount=60_000, payee_account="ACC-TEST-0002")
    auth = authorize_review(claim, 25_000, "REV-1")
    assert (auth.amount, auth.source, auth.payee_account) == (25_000, "human", "ACC-TEST-0001")
    assert authorize_review(claim, 50_000, "REV-1").amount == 50_000  # the cap
    for amount in (0, -1, 50_001):
        with pytest.raises(AuthorizationError):
            authorize_review(claim, amount, "REV-1")
    with pytest.raises(AuthorizationError):
        authorize_review(claim, 1, " ")
