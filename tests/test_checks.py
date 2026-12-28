import pytest

from claimgate.route.checks import arithmetic, count
from claimgate.schema import LineItem, Receipt


def receipt(prices: list[str | None], total: str | None, **values: str) -> Receipt:
    return Receipt(items=[LineItem(name="x", price=p) for p in prices], total=total, **values)


@pytest.mark.parametrize(
    ("shown", "expected"),
    [
        (receipt(["10.000", "5.000"], "15.000"), "pass"),
        (receipt(["10.000", "5.000"], "15.000", tax="1.500"), "pass"),           # tax included
        (receipt(["10.000"], "8.000", discount="-2.000", tax="800"), "pass"),
        (receipt(["10.000"], "10.500", tax="1.000", service="500", discount="1.000"), "pass"),
        (receipt(["10.000"], "10.100"), "pass"),                                 # within 1%
        (receipt(["10.000"], "10.200"), "fail"),
        (receipt(["10.000", None], "10.000"), "unknown"),
        (receipt(["10.000"], None), "unknown"),
        (receipt([], "10.000"), "unknown"),
    ],
)
def test_arithmetic(shown: Receipt, expected: str) -> None:
    assert arithmetic(shown) == expected


@pytest.mark.parametrize(
    ("counts", "printed", "expected"),
    [
        (["1", "2 x"], "3", "pass"), (["1.00", "2,00"], "3 items", "pass"), (["1"], "2", "fail"),
        (["1", None], "1", "unknown"), (["1"], None, "unknown"), ([], "0", "unknown"),
    ],
)
def test_count(counts: list[str | None], printed: str | None, expected: str) -> None:
    items = [LineItem(name="x", count=c, price="1") for c in counts]
    assert count(Receipt(items=items, item_count=printed)) == expected
