"""Matching of names and items. Deterministic; no model."""

from collections.abc import Sequence
from typing import NamedTuple

from rapidfuzz import fuzz

from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import normalize
from claimgate.schema import ClaimItem, Receipt

SIMILAR = 0.8


class ReadItem(NamedTuple):
    """An extracted item. The price is None when it can't be read."""

    name: str
    price: int | None


class Pair(NamedTuple):
    claimed: int
    extracted: int | None
    exact: bool


def read_items(receipt: Receipt) -> list[ReadItem]:
    return [ReadItem(i.name, normalize_money(i.price)) for i in receipt.items]


def similar(a: str, b: str) -> float:
    return float(fuzz.ratio(normalize(a), normalize(b))) / 100


def item_overlap(
    a: Sequence[ClaimItem | ReadItem], b: Sequence[ClaimItem | ReadItem]
) -> float:
    """Shared (name, price) pairs divided by all distinct pairs."""
    left = {(normalize(i.name), i.price) for i in a}
    right = {(normalize(i.name), i.price) for i in b}
    union = left | right
    return len(left & right) / len(union) if union else 0.0


def pair_items(
    claimed: Sequence[ClaimItem], extracted: Sequence[ReadItem], threshold: float = SIMILAR
) -> list[Pair]:
    """Exact pairs first, then equal price with a similar name. Each item is used once."""
    free = set(range(len(extracted)))
    pairs: dict[int, Pair] = {}
    for i, want in enumerate(claimed):
        for j in sorted(free):
            same_price = extracted[j].price == want.price
            if same_price and normalize(extracted[j].name) == normalize(want.name):
                pairs[i] = Pair(i, j, True)
                free.discard(j)
                break
    near = sorted(
        (-similar(want.name, extracted[j].name), i, j)
        for i, want in enumerate(claimed)
        if i not in pairs
        for j in free
        if extracted[j].price == want.price
    )
    for negative, i, j in near:
        if -negative >= threshold and i not in pairs and j in free:
            pairs[i] = Pair(i, j, False)
            free.discard(j)
    return [pairs.get(i, Pair(i, None, False)) for i in range(len(claimed))]
