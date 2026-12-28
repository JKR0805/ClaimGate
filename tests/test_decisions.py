import pytest

from claimgate.evaluate.decisions import Decided, reweight, summarize
from claimgate.schema import ClaimKind, ClaimTruth, Outcome, OutcomeName


def row(kind: ClaimKind, outcome: OutcomeName, paid: int, allowed: int, claimed: int) -> Decided:
    return Decided(
        Outcome(claim_id="c", receipt_id="r", outcome=outcome, amount_paid=paid, route=[],
                cost_usd=0.002, latency_ms=1, flags=[]),
        ClaimTruth(claim_id="c", kind=kind, complication=None, max_auto_pay=allowed), claimed,
    )


ROWS = [
    row("valid", "paid", 100, 100, 100),
    row("valid", "paid", 80, 100, 100),          # underpaid: not wrong, not completed
    row("valid", "rejected", 0, 100, 100),
    row("valid", "review", 0, 100, 100),
    row("amount_inflated", "paid", 120, 100, 120),
    row("excluded_item", "review", 0, 0, 50),
]


def test_summary() -> None:
    s = summarize(ROWS)
    assert s.automation == pytest.approx(4 / 6)
    assert s.wrong_pay_rate == pytest.approx(1 / 3)
    assert s.overpaid_share == pytest.approx(20 / 300)
    assert s.valid_completed == pytest.approx(1 / 4) and s.valid_rejected == pytest.approx(1 / 4)
    assert s.cost_per_1k == pytest.approx(2.0)
    assert s.wrong_by_kind == {"amount_inflated": 1}


def test_no_payments_has_no_rate() -> None:
    assert summarize([ROWS[5]]).wrong_pay_rate is None
    assert summarize([ROWS[5]]).automation == 0


def test_reweight() -> None:
    assert reweight(ROWS, 2 / 6).wrong_pay_rate == pytest.approx(1 / 3)  # the actual share
    # 10% invalid: valid claims weigh 0.225 each and invalid ones 0.05 each.
    assert reweight(ROWS, 0.10).wrong_pay_rate == pytest.approx(0.05 / 0.50)
    with pytest.raises(ValueError):
        reweight(ROWS[:4], 0.1)
