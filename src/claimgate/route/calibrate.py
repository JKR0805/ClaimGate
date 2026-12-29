"""Choosing the confidence threshold, with a limit on wrong automatic payments.

Two steps, each run once and saved to a file that is never overwritten:
1. `write_order` fixes the thresholds and the order of testing them, on validation receipts.
2. `write_calibration` tests them in that order on the calibration receipts.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from claimgate import settings
from claimgate.data.claims import load_claims, load_truth, one_per_receipt
from claimgate.data.splits import load, load_splits
from claimgate.errors import CalibrationError
from claimgate.extract.base import answers_by_name, pick_method
from claimgate.policy.rules import load_policy
from claimgate.route.cascade import finish, route
from claimgate.route.confidence import Kind, score
from claimgate.schema import Claim, ClaimTruth, Extraction, Part

ALPHAS = (0.05, 0.075, 0.10, 0.15)
DELTA = 0.10
Pairs = Sequence[tuple[Claim, ClaimTruth]]
Stored = Mapping[str, Extraction]  # by the name of the image


def image_name(claim: Claim) -> str:
    return Path(claim.image_path).stem


def require_all(pairs: Pairs, stored: Stored, method: str) -> None:
    """A missing answer would look like a claim sent to a person, so it stops the run."""
    missing = sorted({image_name(c) for c, _ in pairs} - set(stored))
    if missing:
        raise CalibrationError(
            f"{method} has no answer for {len(missing)} images, such as {', '.join(missing[:3])}"
        )


def p_value(wrong: int, payments: int, alpha: float) -> float:
    """How likely so few wrong payments would be if the true rate were `alpha`."""
    if payments == 0:
        return 1.0
    from scipy.stats import binom

    return float(binom.cdf(wrong, payments, alpha))


def measure(
    pairs: Pairs, small: Stored, strong: Stored | None, threshold: float, kind: Kind
) -> tuple[int, int]:
    """Automatic payments and wrong ones, over the whole path."""
    payments = wrong = 0
    for claim, truth in pairs:
        name = image_name(claim)
        found = route(
            small[name], None if strong is None else lambda n=name: strong[n],  # type: ignore[misc]
            threshold, kind,
        )
        outcome = finish(claim, found.accepted, [found.reason])
        payments += outcome.outcome == "paid"
        wrong += outcome.amount_paid > truth.max_auto_pay
    return payments, wrong


def _check(pairs: Pairs, part: Part, small: Stored, strong: Stored | None) -> None:
    if any(c.part != part for c, _ in pairs):
        raise CalibrationError(f"only {part} claims may be used here")
    if len({c.receipt_id for c, _ in pairs}) != len(pairs):
        raise CalibrationError("only one claim per receipt may be used")
    if not pairs:
        raise CalibrationError("there are no claims")
    require_all(pairs, small, "the small model")
    if strong is not None:
        require_all(pairs, strong, "the strong model")


def threshold_grid(scores: Sequence[float]) -> list[float]:
    """0, which leaves only the checks, and the deciles of the scores."""
    deciles = np.quantile(np.asarray(scores, dtype=float), np.arange(1, 10) / 10)
    return sorted({0.0, *(round(float(q), 6) for q in deciles)})


def order_thresholds(
    pairs: Pairs, small: Stored, strong: Stored | None, kind: Kind = "min"
) -> list[dict[str, float]]:
    """Most promising first: the lowest p on validation, and the stricter one of equals."""
    _check(pairs, "validation", small, strong)
    steps = []
    for threshold in threshold_grid([score(small[image_name(c)], kind) for c, _ in pairs]):
        n, k = measure(pairs, small, strong, threshold, kind)
        steps.append({"threshold": threshold, "payments": n, "wrong": k,
                      "p": p_value(k, n, ALPHAS[0])})
    return sorted(steps, key=lambda s: (s["p"], -s["threshold"]))


def calibrate(
    pairs: Pairs, small: Stored, strong: Stored | None, thresholds: Sequence[float],
    kind: Kind = "min", alphas: Sequence[float] = ALPHAS, delta: float = DELTA,
) -> dict[str, Any]:
    """Test `thresholds` in the order given and stop at the first failure.

    Only when none passes is the next, looser limit tried. Every limit tried is in the result.
    """
    _check(pairs, "calibration", small, strong)
    counts: dict[float, tuple[int, int]] = {}
    tried = []
    for alpha in alphas:
        steps, passed = [], []
        for threshold in thresholds:
            if threshold not in counts:
                counts[threshold] = measure(pairs, small, strong, threshold, kind)
            n, k = counts[threshold]
            step = {"threshold": threshold, "payments": n, "wrong": k, "p": p_value(k, n, alpha)}
            steps.append(step)
            if step["p"] > delta:
                break
            passed.append(step)
        tried.append({"alpha": alpha, "steps": steps})
        if passed:
            best = max(passed, key=lambda s: (s["payments"], s["threshold"]))
            return {"alpha": alpha, "delta": delta, "chosen": best, "tried": tried}
    return {"alpha": None, "delta": delta, "chosen": None, "tried": tried}


def _paths(policy: str, folder: Path) -> tuple[Path, Path]:
    return folder / f"{policy}.order.json", folder / f"{policy}.json"


def _refuse_existing(path: Path) -> None:
    if path.exists():
        raise CalibrationError(f"{path.name} already exists and is never overwritten")


def _save(path: Path, data: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(data, indent=1) + "\n")
    return path


def _sha256(path: Path) -> str:
    # Git may change line endings, so they are left out of the hash.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def _about(
    policy: str, methods: tuple[str, str | None], kind: Kind, pairs: Pairs
) -> dict[str, Any]:
    return {
        "policy": policy, "small_method": methods[0], "strong_method": methods[1], "kind": kind,
        "policy_version": load_policy().version, "splits_hash": load_splits().hash,
        "receipts": len(pairs),
    }


def write_order(
    policy: str, pairs: Pairs, small: Stored, strong: Stored | None,
    methods: tuple[str, str | None], kind: Kind, folder: Path | None = None,
) -> Path:
    path = _paths(policy, folder or settings.CALIBRATION_DIR)[0]
    _refuse_existing(path)
    steps = order_thresholds(pairs, small, strong, kind)
    return _save(path, {**_about(policy, methods, kind, pairs), "order": steps})


def write_calibration(
    policy: str, pairs: Pairs, small: Stored, strong: Stored | None,
    methods: tuple[str, str | None], folder: Path | None = None,
) -> Path:
    order_path, path = _paths(policy, folder or settings.CALIBRATION_DIR)
    _refuse_existing(path)
    if not order_path.is_file():
        raise CalibrationError(f"{order_path.name} must be written first")
    order = json.loads(order_path.read_text(encoding="utf-8"))
    about = _about(policy, methods, order["kind"], pairs)
    changed = [k for k in about if k != "receipts" and about[k] != order[k]]
    if changed:
        raise CalibrationError(f"the order was made with another {', '.join(changed)}")
    thresholds = [s["threshold"] for s in order["order"]]
    result = calibrate(pairs, small, strong, thresholds, order["kind"])
    return _save(path, {**about, "order_file_sha256": _sha256(order_path), **result})


def load_calibration(policy: str, folder: Path | None = None) -> dict[str, Any] | None:
    """The saved result, or None if there is none yet."""
    order_path, path = _paths(policy, folder or settings.CALIBRATION_DIR)
    if not path.is_file():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    if not order_path.is_file() or data["order_file_sha256"] != _sha256(order_path):
        raise CalibrationError(f"{path.name} does not belong to {order_path.name}")
    return data


def _inputs(
    policy: str, part: Part
) -> tuple[Pairs, Stored, Stored | None, tuple[str, str | None]]:
    if policy not in ("small_base", "small_adapter", "cascade"):
        raise CalibrationError(f"{policy!r} has no threshold")
    # The order is set on receipts that have no copy in `train` or `calibration`.
    receipts = {e.receipt_id for e in load(part, None, "all" if part == "validation" else None)}
    truth = load_truth(part, settings.CLAIMS_DIR)
    pairs = [(c, truth[c.claim_id]) for c in load_claims(part, settings.CLAIMS_DIR)
             if c.receipt_id in receipts]
    stored = answers_by_name([settings.EXTRACTIONS_DIR / f"{part}.jsonl"])
    small = pick_method(stored, "small_base" if policy == "small_base" else "small_adapter")
    strong = pick_method(stored, "strong") if policy == "cascade" else None
    if small is None or (policy == "cascade" and strong is None):
        raise CalibrationError(f"the answers for {policy} on {part} are not stored yet")
    return (one_per_receipt(pairs, seed=0), stored[small], stored[strong] if strong else None,
            (small, strong))


def order_policy(policy: str, kind: Kind) -> Path:
    _refuse_existing(_paths(policy, settings.CALIBRATION_DIR)[0])
    pairs, small, strong, methods = _inputs(policy, "validation")
    return write_order(policy, pairs, small, strong, methods, kind)


def calibrate_policy(policy: str) -> Path:
    _refuse_existing(_paths(policy, settings.CALIBRATION_DIR)[1])
    pairs, small, strong, methods = _inputs(policy, "calibration")
    return write_calibration(policy, pairs, small, strong, methods)
