from collections.abc import Callable

import pytest

from claimgate.route.cascade import finish, route
from claimgate.schema import Extraction, LineItem, Receipt
from fakes import make_claim, make_extraction, make_receipt

BAD_SUM = make_receipt(total="55.000")


def sure(receipt: Receipt | None = None, level: float = 0.9) -> Extraction:
    found = make_extraction(receipt)
    assert found.receipt is not None
    paths = ["total"] + [f"items[{i}].{f}" for i in range(len(found.receipt.items))
                         for f in ("name", "price")]
    return found.model_copy(update={"field_probs": dict.fromkeys(paths, level)})


def giving(extraction: Extraction) -> Callable[[], Extraction]:
    return lambda: extraction


def never() -> Extraction:
    raise AssertionError("the strong model must not be called")


def test_accepts_the_small_result() -> None:
    small = sure()
    for limit in (0.0, 0.9):
        assert route(small, never, limit) == (small, "small", [small])


@pytest.mark.parametrize("small", [
    sure(level=0.89), make_extraction(), make_extraction(failure="invalid_json"),
    sure(BAD_SUM), sure(make_receipt(item_count="7", items=[
        LineItem(name="Nasi Goreng", count="1", price="30.000"),
        LineItem(name="Es Teh", count="1", price="10.000")])),
])
def test_escalates(small: Extraction) -> None:
    strong = make_extraction()
    assert route(small, giving(strong), 0.9) == (strong, "strong_arithmetic", [small, strong])


def test_agreement_when_the_sum_fails() -> None:
    small = make_extraction(BAD_SUM)
    same = make_extraction(make_receipt(total="Rp 55,000"))
    assert route(small, giving(same), 0.9).reason == "strong_agreement"
    other_total = make_extraction(make_receipt(total="56.000"))
    other_item = make_extraction(make_receipt(
        total="55.000", items=[LineItem(name="Nasi Goreng", price="30.000")]))
    twice = make_extraction(make_receipt(
        total="55.000", items=[*make_receipt().items, make_receipt().items[1]]))
    for strong in (other_total, other_item, twice):
        found = route(small, giving(strong), 0.9)
        assert found.accepted is None and found.reason == "review" and len(found.calls) == 2


def test_two_unreadable_totals_do_not_agree() -> None:
    blank = make_extraction(make_receipt(total=None))
    assert route(blank, giving(blank), 0.5).accepted is None


@pytest.mark.parametrize("error", [TimeoutError, ConnectionError, RuntimeError])
def test_errors_give_review(error: type[Exception]) -> None:
    def fail() -> Extraction:  # also an open breaker or a spent budget
        raise error

    found = route(sure(level=0.1), fail, 0.9)
    assert found.accepted is None and found.reason == "review"


def test_failed_or_missing_strong_model_gives_review() -> None:
    small = sure(level=0.1)
    for failure in ("timeout", "error", "invalid_json"):
        assert route(small, giving(make_extraction(failure=failure)), 0.9).accepted is None
    assert route(small, None, 0.9).accepted is None


def test_finish() -> None:
    paid = finish(make_claim(), make_extraction(), ["small"], 0.5, 7)
    assert (paid.outcome, paid.amount_paid, paid.cost_usd, paid.latency_ms) == ("paid", 40_000, 0.5, 7)
    held = finish(make_claim(), None, ["review"])
    assert (held.outcome, held.amount_paid, held.flags) == ("review", 0, ["ROUTE"])
