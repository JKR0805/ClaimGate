import math

import numpy as np
import pytest

from claimgate.evaluate.bootstrap import by_receipt, f1, interval, paired, ratio


def test_claims_of_one_receipt_stay_together() -> None:
    # Two receipts with 50 identical claims each. Resampling receipts can only give 0, 1/2 or 1;
    # treating the 100 claims as independent would give about 0.40 to 0.60.
    rows = [("a", 1)] * 50 + [("b", 0)] * 50
    sums = by_receipt(rows, lambda r: r[0], lambda r: (r[1], 1))
    assert sums["a"].tolist() == [50, 50]
    found = interval(sums)
    assert (found.point, found.low, found.high, found.receipts) == (0.5, 0.0, 1.0, 2)


def test_known_proportion() -> None:
    # 50 of 100 receipts: the normal approximation gives 0.402 to 0.598.
    found = interval({i: np.array([i % 2, 1.0]) for i in range(100)})
    assert found.low == pytest.approx(0.402, abs=0.015)
    assert found.high == pytest.approx(0.598, abs=0.015)


def test_seeded_and_independent_of_order() -> None:
    sums = {str(i): np.array([math.sin(i), 1.0]) for i in range(40)}
    backwards = dict(reversed(sums.items()))
    assert interval(sums, seed=1) == interval(backwards, seed=1)
    assert interval(sums, seed=1) != interval(sums, seed=2)


def test_paired_uses_the_same_receipts() -> None:
    first = {i: np.array([i % 2, 1.0]) for i in range(30)}
    same = paired(first, first)
    assert (same.point, same.low, same.high) == (0, 0, 0)
    better = {i: np.array([1.0, 1.0]) for i in range(30)}
    assert paired(better, first).point == pytest.approx(0.5)
    with pytest.raises(ValueError, match="same receipts"):
        paired(first, {0: np.array([1.0, 1.0])})


def test_undefined_resamples_are_counted() -> None:
    # Only one of two receipts has a payment, so a quarter of the resamples have none.
    found = interval({"a": np.array([1.0, 1.0]), "b": np.array([0.0, 0.0])})
    assert found.point == 1 and found.undefined == pytest.approx(2500, abs=200)
    none = interval({"a": np.array([0.0, 0.0])})
    assert math.isnan(none.point) and none.undefined == 10_000
    with pytest.raises(ValueError):
        interval({})


def test_statistics() -> None:
    assert f1(np.array([[3, 2, 5], [0, 0, 0]])).tolist() == pytest.approx([6 / 13, 0])
    assert ratio(np.array([[1, 4]])).tolist() == [0.25]
