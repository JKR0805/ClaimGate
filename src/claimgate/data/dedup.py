"""Near-duplicate images and receipts with identical contents."""

from collections.abc import Sequence
from itertools import combinations
from typing import Protocol

from PIL import Image

from claimgate.normalize.money import normalize_money
from claimgate.normalize.text import normalize
from claimgate.schema import Receipt

NEAR_DISTANCE = 6

Contents = tuple[int, tuple[tuple[str, int | None], ...]]


class HasImage(Protocol):
    @property
    def receipt_id(self) -> str: ...
    @property
    def phash(self) -> str: ...
    @property
    def target(self) -> Receipt: ...


def phash(image: Image.Image) -> str:
    import imagehash

    return str(imagehash.phash(image))


def distance(a: str, b: str) -> int:
    return (int(a, 16) ^ int(b, 16)).bit_count()


def contents(receipt: Receipt) -> Contents | None:
    """Total and items, or None when there is too little to compare."""
    total = normalize_money(receipt.total)
    if total is None or not receipt.items:
        return None
    items = sorted(
        ((normalize(i.name), normalize_money(i.price)) for i in receipt.items),
        key=lambda pair: (pair[0], pair[1] is None, pair[1] or 0),
    )
    return total, tuple(items)


def near_pairs(rows: Sequence[HasImage], limit: int = NEAR_DISTANCE) -> list[tuple[str, str]]:
    hashes = [(r.receipt_id, int(r.phash, 16)) for r in rows]
    return [
        (a, b)
        for (a, x), (b, y) in combinations(hashes, 2)
        if (x ^ y).bit_count() <= limit
    ]


def same_contents_pairs(rows: Sequence[HasImage]) -> list[tuple[str, str]]:
    seen: dict[Contents, str] = {}
    pairs = []
    for row in rows:
        key = contents(row.target)
        if key is None:
            continue
        if key in seen:
            pairs.append((seen[key], row.receipt_id))
        else:
            seen[key] = row.receipt_id
    return pairs


def groups(rows: Sequence[HasImage]) -> list[list[str]]:
    """Connected sets of receipts, linked by image or by contents, in input order."""
    parent = {r.receipt_id: r.receipt_id for r in rows}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for a, b in [*near_pairs(rows), *same_contents_pairs(rows)]:
        parent[find(b)] = find(a)
    found: dict[str, list[str]] = {}
    for row in rows:
        found.setdefault(find(row.receipt_id), []).append(row.receipt_id)
    return list(found.values())
