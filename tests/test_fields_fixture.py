import pytest

from claimgate.evaluate.fields import score
from claimgate.extract.parse import parse_receipt
from claimgate.schema import LineItem, Receipt


def item(name: str, price: str) -> LineItem:
    return LineItem(name=name, price=price)


GOLD = {
    "A": Receipt(items=[item("Nasi Goreng", "25.000"), item("Es Teh", "5.000")], total="30.000"),
    "B": Receipt(items=[item("Kopi", "10.000")], total="10.000", cash="20.000", change="10.000"),
    "C": Receipt(total="50.000"),
}
PREDICTED = {
    "A": Receipt(items=[item("nasi goreng", "25,000"), item("Es Teh", "6.000")], total="30000"),
    "B": parse_receipt("{not json")[0],
    "C": Receipt(total="50.000", tax="5.000"),
}


def test_fixture() -> None:
    s = score(GOLD, PREDICTED)
    assert (s.micro.tp, s.micro.fp, s.micro.fn) == (3, 2, 5)
    assert s.micro.precision == pytest.approx(0.6)
    assert s.micro.recall == pytest.approx(0.375)
    assert s.micro.f1 == pytest.approx(0.4615, abs=1e-4)
    assert s.fields["total"].f1 == pytest.approx(0.8)
    assert s.fields["items"].f1 == pytest.approx(0.4)
    assert s.valid_outputs == pytest.approx(2 / 3)
    assert s.exact_total == pytest.approx(2 / 3)


def test_gold_scores_one_and_empty_scores_zero() -> None:
    assert score(GOLD, dict(GOLD)).micro.f1 == 1.0
    empty = score(GOLD, {})
    assert empty.micro.f1 == 0.0 and empty.micro.fn == 8 and empty.valid_outputs == 0.0
