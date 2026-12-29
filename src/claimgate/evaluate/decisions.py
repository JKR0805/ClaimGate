"""Decision metrics. `paid` always means paid without a person."""

from collections import Counter
from collections.abc import Sequence
from typing import NamedTuple

from claimgate.schema import ClaimTruth, Model, Outcome


class Decided(NamedTuple):
    outcome: Outcome
    truth: ClaimTruth
    claimed_amount: int


class DecisionSummary(Model):
    claims: int
    automatic_payments: int
    wrong_payments: int
    automation: float | None
    wrong_pay_rate: float | None
    overpaid_share: float | None
    valid_completed: float | None
    valid_rejected: float | None
    cost_per_1k: float | None
    wrong_by_kind: dict[str, int]
    claims_by_kind: dict[str, int]


def is_wrong(d: Decided) -> bool:
    return d.outcome.outcome == "paid" and d.outcome.amount_paid > d.truth.max_auto_pay


def is_correct(d: Decided) -> bool:
    """Right without a person: a valid claim paid in full, or an invalid one not overpaid."""
    if d.outcome.outcome == "review":
        return False
    if d.truth.kind == "valid":
        return d.outcome.outcome == "paid" and d.outcome.amount_paid == d.claimed_amount
    return not is_wrong(d)


def _ratio(top: float, bottom: float) -> float | None:
    return top / bottom if bottom else None


def _summary(rows: Sequence[Decided], weights: Sequence[float]) -> DecisionSummary:
    pairs = list(zip(rows, weights, strict=True))
    paid = [(d, w) for d, w in pairs if d.outcome.outcome == "paid"]
    valid = [(d, w) for d, w in pairs if d.truth.kind == "valid"]
    everything = sum(weights)
    return DecisionSummary(
        claims=len(rows),
        automatic_payments=len(paid),
        wrong_payments=sum(is_wrong(d) for d in rows),
        automation=_ratio(sum(w for d, w in pairs if d.outcome.outcome != "review"), everything),
        wrong_pay_rate=_ratio(sum(w for d, w in paid if is_wrong(d)), sum(w for _, w in paid)),
        overpaid_share=_ratio(
            sum(w * max(0, d.outcome.amount_paid - d.truth.max_auto_pay) for d, w in paid),
            sum(w * d.outcome.amount_paid for d, w in paid),
        ),
        valid_completed=_ratio(
            sum(w for d, w in valid if d.outcome.outcome == "paid"
                and d.outcome.amount_paid == d.claimed_amount),
            sum(w for _, w in valid),
        ),
        valid_rejected=_ratio(
            sum(w for d, w in valid if d.outcome.outcome == "rejected"),
            sum(w for _, w in valid),
        ),
        cost_per_1k=_ratio(1000 * sum(w * d.outcome.cost_usd for d, w in pairs), everything),
        wrong_by_kind=dict(Counter(d.truth.kind for d in rows if is_wrong(d))),
        claims_by_kind=dict(Counter(d.truth.kind for d in rows)),
    )


def summarize(rows: Sequence[Decided]) -> DecisionSummary:
    return _summary(rows, [1.0] * len(rows))


def reweight(rows: Sequence[Decided], violation_rate: float) -> DecisionSummary:
    """The same outcomes as if `violation_rate` of all claims were invalid."""
    if not 0 <= violation_rate <= 1:
        raise ValueError("violation_rate must be from 0 to 1")
    valid = sum(d.truth.kind == "valid" for d in rows)
    invalid = len(rows) - valid
    if (violation_rate < 1 and not valid) or (violation_rate > 0 and not invalid):
        raise ValueError("both valid and invalid claims are needed")
    share = {
        True: (1 - violation_rate) / valid if valid else 0.0,
        False: violation_rate / invalid if invalid else 0.0,
    }
    return _summary(rows, [share[d.truth.kind == "valid"] for d in rows])
