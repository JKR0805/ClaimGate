import pytest

from claimgate.policy.match import ReadItem, item_overlap, pair_items, similar
from claimgate.schema import ClaimItem


def test_similar_uses_normalised_text() -> None:
    assert similar("Es  TEH.", "es teh") == 1.0
    assert similar("abcd", "abce") == pytest.approx(0.75)


def test_overlap() -> None:
    a = [ClaimItem(name="A", price=1), ClaimItem(name="B", price=2)]
    assert item_overlap(a, [ReadItem("a", 1), ReadItem("C", 3)]) == pytest.approx(1 / 3)
    assert item_overlap([], []) == 0.0


def test_exact_pairs_win_and_items_are_used_once() -> None:
    claimed = [ClaimItem(name="Kopi Susu", price=10), ClaimItem(name="Kopi Susu", price=10)]
    found = [ReadItem("Kopi Susus", 10), ReadItem("kopi susu", 10)]
    pairs = pair_items(claimed, found)
    assert [(p.extracted, p.exact) for p in pairs] == [(1, True), (0, False)]
    assert [p.extracted for p in pair_items(claimed, found[1:])] == [0, None]


def test_price_must_be_equal_and_readable() -> None:
    claimed = [ClaimItem(name="Kopi", price=10)]
    assert pair_items(claimed, [ReadItem("Kopi", 11)])[0].extracted is None
    assert pair_items(claimed, [ReadItem("Kopi", None)])[0].extracted is None


def test_similarity_limit() -> None:
    claimed = [ClaimItem(name="abcde", price=1)]
    assert pair_items(claimed, [ReadItem("abcdx", 1)])[0].extracted == 0      # 0.8
    assert pair_items(claimed, [ReadItem("abcxy", 1)])[0].extracted is None   # 0.6
