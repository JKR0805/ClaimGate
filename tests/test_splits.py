from pathlib import Path

import pytest

from claimgate import settings
from claimgate.data import splits
from claimgate.data.cord import CordRow, index_path
from claimgate.data.dedup import groups
from claimgate.errors import SplitError
from claimgate.schema import LineItem, Receipt


def row(split: str, i: int, phash: int, total: str | None, name: str = "Kopi") -> CordRow:
    return CordRow(
        receipt_id=f"cord-{split}-{i:04d}", split=split, image_path="x.png", sha256=str(i),
        phash=f"{phash:016x}",
        target=Receipt(items=[LineItem(name=name, price=total)] if total else [], total=total),
    )


def spread(i: int) -> int:
    """Hashes far apart from each other."""
    import random

    return random.Random(i).getrandbits(64)


@pytest.fixture
def cached(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(settings, "DATA_CACHE", tmp_path / "cache")
    monkeypatch.setattr(settings, "SPLITS_PATH", tmp_path / "splits.json")
    monkeypatch.setattr(settings, "VALIDATION_CLEAN_PATH", tmp_path / "clean.json")
    monkeypatch.setattr(settings, "TEST_LOG", tmp_path / "access.log")
    # Receipts 0-19 share their contents; the others are all different.
    sizes = {"train": 800, "validation": 5, "test": 5}
    offset = 0
    for split, n in sizes.items():
        rows = [
            row(split, i, spread(offset + i),
                "5.000" if split == "train" and i < 20 else str(10_000 + offset + i))
            for i in range(n)
        ]
        offset += n
        index_path(split).parent.mkdir(parents=True, exist_ok=True)
        index_path(split).write_text("\n".join(r.model_dump_json() for r in rows))
    return tmp_path


def test_split_sizes_and_groups(cached: Path) -> None:
    s = splits.make_splits(seed=0)
    assert (len(s.train), len(s.calibration)) == (600, 200)
    assert not set(s.train) & set(s.calibration)
    twins = {f"cord-train-{i:04d}" for i in range(20)}
    assert twins <= set(s.train) or twins <= set(s.calibration)
    assert [e.receipt_id for e in splits.load("train")] == s.train


def test_no_overwrite_and_tampering(cached: Path) -> None:
    splits.make_splits()
    with pytest.raises(SplitError):
        splits.make_splits()
    path = settings.SPLITS_PATH
    path.write_text(path.read_text().replace("cord-train-0001", "cord-train-0002", 1))
    with pytest.raises(SplitError, match="hash"):
        splits.load("train")


def test_test_access_needs_a_purpose_and_is_logged(cached: Path) -> None:
    splits.make_splits()
    before = settings.TEST_LOG.read_text().count("\n")
    for purpose in (None, " "):
        with pytest.raises(SplitError):
            splits.load("test", purpose=purpose)
    splits.load("test", purpose="unit test")
    lines = settings.TEST_LOG.read_text().splitlines()
    assert len(lines) == before + 1 and lines[-1].endswith("unit test")
    splits.load("validation")
    assert len(settings.TEST_LOG.read_text().splitlines()) == before + 1


def test_groups_link_images_and_contents_but_not_missing_values() -> None:
    rows = [
        row("train", 0, 0, "1.000"),
        row("train", 1, 0b111111, "2.000"),             # 6 bits from 0: near
        row("train", 2, spread(2), "2,000"),            # same contents as 1
        row("train", 3, spread(3), None),
        row("train", 4, spread(4), None),               # both lack a total: not linked
        row("train", 5, 0b1111111 << 20, "3.000"),      # 7 bits from 0: not near
    ]
    assert sorted(len(g) for g in groups(rows)) == [1, 1, 1, 3]


def test_clean_validation_leaves_out_copies(cached: Path) -> None:
    s = splits.make_splits()
    train, calibration = (
        next(e for e in splits.load(part) if e.receipt_id > "cord-train-0019")
        for part in ("train", "calibration")
    )
    path = index_path("validation")
    rows = [CordRow.model_validate_json(x) for x in path.read_text().splitlines()]
    rows[1] = rows[1].model_copy(update={"target": train.target})         # same contents
    rows[2] = rows[2].model_copy(update={"phash": calibration.phash})     # same photo
    path.write_text("\n".join(r.model_dump_json() for r in rows))

    with pytest.raises(SplitError, match="missing"):
        splits.load("validation", clean="train")
    repeats = splits.make_validation_clean()
    assert list(repeats.train) == [s.validation[1]]
    assert list(repeats.calibration) == [s.validation[2]]

    def ids(**options: str) -> list[str]:
        return [e.receipt_id for e in splits.load("validation", **options)]  # type: ignore[arg-type]

    assert ids() == s.validation
    assert ids(clean="train") == [i for i in s.validation if i != s.validation[1]]
    assert ids(clean="all") == [s.validation[0], *s.validation[3:]]
    with pytest.raises(SplitError, match="never overwritten"):
        splits.make_validation_clean()
    with pytest.raises(SplitError, match="Only validation"):
        splits.load("train", clean="train")
    settings.VALIDATION_CLEAN_PATH.write_text(
        repeats.model_copy(update={"splits_hash": "x"}).model_dump_json()
    )
    with pytest.raises(SplitError, match="another split"):
        splits.load("validation", clean="train")
