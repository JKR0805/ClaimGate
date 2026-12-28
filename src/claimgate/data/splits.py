"""The fixed split, and the only way to load receipts."""

import hashlib
import json
import random
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claimgate import settings
from claimgate.data.cord import CordRow, index_path
from claimgate.data.dedup import groups, near_pairs, same_contents_pairs
from claimgate.errors import SplitError
from claimgate.schema import Example, Model, Part

CALIBRATION_SIZE = 200


class Splits(Model):
    seed: int
    revision: str
    train: list[str]
    calibration: list[str]
    validation: list[str]
    test: list[str]
    cross_split_near: list[tuple[str, str]]
    cross_split_contents: list[tuple[str, str]]
    hash: str = ""

    def digest(self) -> str:
        body = json.dumps(self.model_dump(exclude={"hash"}), sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()

    def summary(self) -> str:
        return (
            f"train {len(self.train)}, calibration {len(self.calibration)}, "
            f"validation {len(self.validation)}, test {len(self.test)}; crossing official "
            f"splits: {len(self.cross_split_near)} near-duplicate images, "
            f"{len(self.cross_split_contents)} identical contents; hash {self.hash[:12]}"
        )


def _log_test_access(purpose: str | None) -> None:
    if not purpose or not purpose.strip():
        raise SplitError("Loading the test part needs a purpose.")
    settings.TEST_LOG.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with settings.TEST_LOG.open("a", encoding="utf-8") as log:
        log.write(f"{stamp}\t{' '.join(purpose.split())}\n")


def _rows(split: str) -> list[CordRow]:
    path = index_path(split)
    if not path.is_file():
        raise SplitError("CORD is not prepared. Run `claimgate data prepare` first.")
    lines = path.read_text(encoding="utf-8").splitlines()
    return [CordRow.model_validate_json(line) for line in lines]


def assign(rows: Sequence[CordRow], seed: int, target: int) -> tuple[list[str], list[str]]:
    """Whole groups into calibration until it holds `target`; the rest is train."""
    rng = random.Random(seed)
    shuffled = groups(rows)
    rng.shuffle(shuffled)
    calibration: list[str] = []
    train: list[str] = []
    for group in shuffled:
        fits = len(calibration) + len(group) <= target
        (calibration if fits else train).extend(group)
    rng.shuffle(train)  # smaller training sets are the first n of this order
    return train, calibration


def _crossing(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return [(a, b) for a, b in pairs if a.split("-")[1] != b.split("-")[1]]


def make_splits(seed: int = 0) -> Splits:
    path = settings.SPLITS_PATH
    if path.exists():
        raise SplitError(f"{path.name} already exists and is never overwritten.")
    train_rows, validation = _rows("train"), _rows("validation")
    _log_test_access("make_splits: list test IDs and report cross-split duplicates")
    test = _rows("test")
    train, calibration = assign(train_rows, seed, CALIBRATION_SIZE)
    everything = [*train_rows, *validation, *test]
    result = Splits(
        seed=seed,
        revision=settings.CORD_REVISION,
        train=train,
        calibration=calibration,
        validation=[r.receipt_id for r in validation],
        test=[r.receipt_id for r in test],
        cross_split_near=_crossing(near_pairs(everything)),
        cross_split_contents=_crossing(same_contents_pairs(everything)),
    )
    result.hash = result.digest()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result.model_dump(), indent=1) + "\n", encoding="utf-8")
    return result


def load_splits(path: Path | None = None) -> Splits:
    source = path or settings.SPLITS_PATH
    if not source.is_file():
        raise SplitError("There is no split yet. Run `claimgate data split` first.")
    data: Any = json.loads(source.read_text(encoding="utf-8"))
    splits = Splits.model_validate(data)
    if splits.hash != splits.digest():
        raise SplitError(f"{source.name} does not match its hash.")
    return splits


def load(part: Part, purpose: str | None = None) -> list[Example]:
    """Receipts of one part, in the order fixed by the split file."""
    if part == "test":
        _log_test_access(purpose)
    splits = load_splits()
    ids: list[str] = getattr(splits, part)
    official = "train" if part in ("train", "calibration") else part
    by_id = {r.receipt_id: r for r in _rows(official)}
    return [
        Example(part=part, **by_id[i].model_dump(exclude={"split"})) for i in ids
    ]
