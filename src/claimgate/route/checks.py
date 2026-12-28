"""Do the numbers on a receipt agree with each other?"""

import re
from typing import Literal

from claimgate.normalize.money import normalize_money
from claimgate.schema import Receipt

Check = Literal["pass", "fail", "unknown"]
TOLERANCE = 0.01


def arithmetic(receipt: Receipt) -> Check:
    """Total against items, with and without tax, service and discount."""
    total = normalize_money(receipt.total)
    prices = [normalize_money(i.price) for i in receipt.items]
    if total is None or not prices:
        return "unknown"
    known = [p for p in prices if p is not None]
    if len(known) < len(prices):
        return "unknown"
    items = sum(known)
    discount = abs(normalize_money(receipt.discount) or 0)
    extra = (normalize_money(receipt.tax) or 0) + (normalize_money(receipt.service) or 0)
    sums = (items, items - discount, items + extra - discount)
    return "pass" if any(abs(s - total) <= TOLERANCE * abs(total) for s in sums) else "fail"


def _quantity(text: str | None) -> float | None:
    found = re.search(r"\d+(?:[.,]\d+)?", text or "")
    return float(found.group().replace(",", ".")) if found else None


def count(receipt: Receipt) -> Check:
    """The printed number of items against the sum of the item counts."""
    printed = _quantity(receipt.item_count)
    counts = [_quantity(i.count) for i in receipt.items]
    known = [c for c in counts if c is not None]
    if printed is None or not counts or len(known) < len(counts):
        return "unknown"
    return "pass" if abs(sum(known) - printed) < 1e-6 else "fail"
