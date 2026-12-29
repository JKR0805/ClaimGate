import json
from pathlib import Path

import pytest

from claimgate.errors import CalibrationError
from claimgate.route.calibrate import (
    DELTA,
    calibrate,
    load_calibration,
    order_thresholds,
    p_value,
    threshold_grid,
    write_calibration,
    write_order,
)
from claimgate.schema import Claim, ClaimTruth, Extraction, Part
from fakes import make_claim
from test_cascade import sure

Pair = tuple[Claim, ClaimTruth]
METHODS = ("small_adapter:x", None)


@pytest.mark.parametrize(("wrong", "payments", "passes"), [
    (0, 45, True), (0, 44, False), (1, 77, True), (1, 76, False), (0, 0, False),
])
def test_the_limits(wrong: int, payments: int, passes: bool) -> None:
    assert (p_value(wrong, payments, 0.05) <= DELTA) == passes


def world(
    groups: list[tuple[int, float, bool]], part: Part = "calibration"
) -> tuple[list[Pair], dict[str, Extraction]]:
    """Groups of (claims, confidence, payment would be wrong)."""
    pairs, stored = [], {}
    for size, level, wrong in groups:
        for _ in range(size):
            name = f"r{len(pairs):03d}"
            claim = make_claim(claim_id=f"C-{name}", receipt_id=name, part=part,
                               image_path=f"{name}.png")
            truth = ClaimTruth(claim_id=claim.claim_id, complication=None,
                               kind="amount_inflated" if wrong else "valid",
                               max_auto_pay=0 if wrong else 40_000)
            pairs.append((claim, truth))
            stored[name] = sure(level=level)
    return pairs, stored


def test_picks_the_most_payments_among_the_passed() -> None:
    pairs, small = world([(45, 0.9, False), (40, 0.7, False), (10, 0.5, True)])
    result = calibrate(pairs, small, None, [0.9, 0.7, 0.5, 0.8])
    assert result["alpha"] == 0.05
    assert result["chosen"] == {"threshold": 0.7, "payments": 85, "wrong": 0,
                                "p": pytest.approx(0.95**85)}
    steps = result["tried"][0]["steps"]
    assert [s["threshold"] for s in steps] == [0.9, 0.7, 0.5]  # 0.8 comes after the failure


def test_stops_at_the_first_failure() -> None:
    pairs, small = world([(45, 0.9, False), (10, 0.95, True)])
    result = calibrate(pairs, small, None, [0.95, 0.0], alphas=[0.05])
    assert result["chosen"] is None and len(result["tried"][0]["steps"]) == 1


def test_looser_limits_are_reported() -> None:
    pairs, small = world([(30, 0.9, False)])  # 0 of 30: fails 5%, passes 7.5%
    result = calibrate(pairs, small, None, [0.9])
    assert [t["alpha"] for t in result["tried"]] == [0.05, 0.075] and result["alpha"] == 0.075
    pairs, small = world([(5, 0.9, False)])
    result = calibrate(pairs, small, None, [0.9])
    assert len(result["tried"]) == 4 and result["alpha"] is None


def test_the_strong_model_is_part_of_the_path() -> None:
    pairs, small = world([(50, 0.1, False)])
    alone = calibrate(pairs, small, None, [0.9], alphas=[0.05])
    assert alone["chosen"] is None and alone["tried"][0]["steps"][0]["payments"] == 0
    assert calibrate(pairs, small, small, [0.9])["chosen"]["payments"] == 50


def test_order() -> None:
    pairs, small = world([(45, 0.9, False), (10, 0.5, True)], "validation")
    order = order_thresholds(pairs, small, None)
    assert order[0]["threshold"] > 0.5 and order[-1]["threshold"] in (0.0, 0.5)
    assert [s["p"] for s in order] == sorted(s["p"] for s in order)
    assert threshold_grid([0.5] * 5) == [0.0, 0.5]


def test_wrong_inputs_are_refused() -> None:
    pairs, small = world([(3, 0.9, False)])
    with pytest.raises(CalibrationError, match="only validation"):
        order_thresholds(pairs, small, None)
    for part in ("validation", "train", "test"):
        other, stored = world([(3, 0.9, False)], part)
        with pytest.raises(CalibrationError, match="only calibration"):
            calibrate(other, stored, None, [0.0])
    with pytest.raises(CalibrationError, match="one claim per receipt"):
        calibrate([*pairs, pairs[0]], small, None, [0.0])
    with pytest.raises(CalibrationError, match="no answer for 1"):
        calibrate(pairs, dict(list(small.items())[1:]), None, [0.0])
    with pytest.raises(CalibrationError, match="strong model has no answer"):
        calibrate(pairs, small, {}, [0.0])


def test_each_step_runs_once(tmp_path: Path) -> None:
    pairs, small = world([(50, 0.9, False)])
    before, stored = world([(20, 0.9, False)], "validation")
    with pytest.raises(CalibrationError, match="written first"):
        write_calibration("small_adapter", pairs, small, None, METHODS, tmp_path)
    write_order("small_adapter", before, stored, None, METHODS, "min", tmp_path)
    with pytest.raises(CalibrationError, match="another small_method"):
        write_calibration("small_adapter", pairs, small, None, ("small_adapter:y", None), tmp_path)
    assert load_calibration("small_adapter", tmp_path) is None
    path = write_calibration("small_adapter", pairs, small, None, METHODS, tmp_path)
    saved = load_calibration("small_adapter", tmp_path)
    assert saved is not None and saved["chosen"]["payments"] == 50
    first = path.read_bytes()
    for _ in range(2):
        with pytest.raises(CalibrationError, match="never overwritten"):
            write_calibration("small_adapter", pairs, small, None, METHODS, tmp_path)
        with pytest.raises(CalibrationError, match="never overwritten"):
            write_order("small_adapter", before, stored, None, METHODS, "min", tmp_path)
    assert path.read_bytes() == first
    order = tmp_path / "small_adapter.order.json"
    order.write_text(json.dumps({**json.loads(order.read_text()), "kind": "first"}))
    with pytest.raises(CalibrationError, match="does not belong"):
        load_calibration("small_adapter", tmp_path)
