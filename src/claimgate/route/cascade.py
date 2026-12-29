"""Small model first, then the strong one, then a person."""

from collections import Counter
from collections.abc import Callable, Sequence
from typing import Literal, NamedTuple

from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import normalize
from claimgate.policy.engine import decide
from claimgate.policy.match import read_items
from claimgate.route.checks import arithmetic, count
from claimgate.route.confidence import Kind, score
from claimgate.schema import Claim, Extraction, Outcome, Receipt

Reason = Literal["small", "strong_arithmetic", "strong_agreement", "review"]


class RouteResult(NamedTuple):
    accepted: Extraction | None  # None means a person decides
    reason: Reason
    calls: list[Extraction]  # every call that was made, for the cost


def is_valid(extraction: Extraction) -> bool:
    return extraction.failure == "none" and extraction.receipt is not None


def accept_small(small: Extraction, threshold: float, kind: Kind = "min") -> bool:
    receipt = small.receipt
    return (
        receipt is not None and is_valid(small) and score(small, kind) >= threshold
        and arithmetic(receipt) != "fail" and count(receipt) != "fail"
    )


def same_reading(a: Receipt | None, b: Receipt | None) -> bool:
    """The same readable total and the same items, also when an item is listed twice."""
    if a is None or b is None or normalize_money(a.total) is None:
        return False

    def items(receipt: Receipt) -> Counter[tuple[str, int | None]]:
        return Counter((normalize(i.name), i.price) for i in read_items(receipt))

    return normalize_money(a.total) == normalize_money(b.total) and items(a) == items(b)


def route(
    small: Extraction,
    get_strong: Callable[[], Extraction] | None,
    threshold: float,
    kind: Kind = "min",
) -> RouteResult:
    """`get_strong` may raise or return a failure. Both go to review, as does having none."""
    if accept_small(small, threshold, kind):
        return RouteResult(small, "small", [small])
    if get_strong is None:
        return RouteResult(None, "review", [small])
    try:
        strong = get_strong()
    except Exception:  # noqa: BLE001 - provider error, open breaker or spent budget
        return RouteResult(None, "review", [small])
    calls = [small, strong]
    if strong.receipt is not None and is_valid(strong):
        if arithmetic(strong.receipt) == "pass":
            return RouteResult(strong, "strong_arithmetic", calls)
        if is_valid(small) and same_reading(small.receipt, strong.receipt):
            return RouteResult(strong, "strong_agreement", calls)
    return RouteResult(None, "review", calls)


def finish(
    claim: Claim, accepted: Extraction | None, path: Sequence[str],
    cost_usd: float = 0.0, latency_ms: float = 0.0,
) -> Outcome:
    """The engine's decision on an accepted extraction. Without one, the claim is reviewed."""
    verdict = decide(claim, accepted) if accepted is not None else None
    paid = verdict.authorization if verdict else None
    return Outcome(
        claim_id=claim.claim_id, receipt_id=claim.receipt_id,
        outcome=verdict.outcome if verdict else "review",
        amount_paid=paid.amount if paid else 0, route=list(path),
        cost_usd=cost_usd, latency_ms=latency_ms,
        flags=[f.rule_id for f in verdict.flags] if verdict else ["ROUTE"],
    )
