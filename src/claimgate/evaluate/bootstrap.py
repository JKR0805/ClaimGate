"""Intervals that resample receipts, keeping everything from one receipt together.

Each receipt is reduced to a few sums (such as wrong payments and payments), and a statistic
turns summed columns into a number. Resampling then only has to add rows up.
"""

from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from typing import Any, NamedTuple, TypeVar

import numpy as np

T = TypeVar("T")
Array = np.ndarray[Any, Any]
Statistic = Callable[[Array], Array]
_CHUNK = 1000


class Interval(NamedTuple):
    point: float
    low: float
    high: float
    receipts: int
    undefined: int  # resamples without a value, such as no payments at all


def by_receipt(
    rows: Iterable[T], receipt_id: Callable[[T], Hashable], measure: Callable[[T], Sequence[float]]
) -> dict[Hashable, Array]:
    """The summed measures of each receipt."""
    sums: dict[Hashable, Array] = {}
    for row in rows:
        values = np.asarray(measure(row), dtype=float)
        key = receipt_id(row)
        sums[key] = sums[key] + values if key in sums else values
    return sums


def ratio(sums: Array) -> Array:
    """First column divided by the second."""
    top, bottom = sums[..., 0], sums[..., 1]
    out: Array = np.full(np.shape(top), np.nan)
    np.divide(top, bottom, out=out, where=bottom != 0)
    return out


def f1(sums: Array) -> Array:
    """Columns: true positives, false positives, false negatives."""
    tp = sums[..., 0]
    whole = 2 * tp + sums[..., 1] + sums[..., 2]
    out: Array = np.zeros(np.shape(tp))
    np.divide(2 * tp, whole, out=out, where=whole != 0)
    return out


def _interval(
    table: Array, statistic: Statistic, resamples: int, seed: int, level: float
) -> Interval:
    n = len(table)
    if n == 0:
        raise ValueError("there is nothing to resample")
    rng = np.random.default_rng(seed)
    values = []
    for start in range(0, resamples, _CHUNK):
        picked = rng.integers(0, n, size=(min(_CHUNK, resamples - start), n))
        values.append(statistic(table[picked].sum(axis=1)))
    found = np.concatenate(values)
    defined = found[~np.isnan(found)]
    point = float(statistic(table.sum(axis=0)[None])[0])
    if defined.size == 0:
        return Interval(point, float("nan"), float("nan"), n, len(found))
    edge = 100 * (1 - level) / 2
    low, high = np.percentile(defined, [edge, 100 - edge])
    return Interval(point, float(low), float(high), n, int(len(found) - defined.size))


def interval(
    sums: Mapping[Hashable, Array], statistic: Statistic = ratio, resamples: int = 10_000,
    seed: int = 0, level: float = 0.95,
) -> Interval:
    keys = sorted(sums, key=str)
    table = np.array([sums[k] for k in keys])
    return _interval(table, statistic, resamples, seed, level)


def paired(
    first: Mapping[Hashable, Array], second: Mapping[Hashable, Array],
    statistic: Statistic = ratio, resamples: int = 10_000, seed: int = 0, level: float = 0.95,
) -> Interval:
    """The difference first − second, with both measured on the same resampled receipts."""
    if set(first) != set(second):
        raise ValueError("a paired comparison needs the same receipts on both sides")
    keys = sorted(first, key=str)
    table = np.array([np.concatenate([first[k], second[k]]) for k in keys])
    width = len(first[keys[0]]) if keys else 0

    def difference(sums: Array) -> Array:
        result: Array = statistic(sums[..., :width]) - statistic(sums[..., width:])
        return result

    return _interval(table, difference, resamples, seed, level)
