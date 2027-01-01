"""The final tables on a made-up test part, from the command line to the result files."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from claimgate import settings
from claimgate.cli import app
from claimgate.data import label_sets
from claimgate.data.claims import load_claims
from claimgate.errors import SplitError
from claimgate.extract.base import load_extractions
from claimgate.route import replay
from claimgate.schema import Example, Extraction
from fakes import make_examples

FIXED = ("r003", "r007")
COPIED = {"r001", "r002"}


class Splits:
    hash = "h"


class GoldReader:
    """Reads every photo correctly. It knows a photo by its receipt or its claim."""

    def __init__(self, method: str, examples: list[Example]) -> None:
        self.method, self.targets = method, {e.receipt_id: e.target for e in examples}
        self.seen: list[Path] = []

    def extract(self, image_path: Path) -> Extraction:
        self.seen.append(image_path)
        name = image_path.stem
        if name.startswith("CLM-"):
            part = "test_corrected" if "corrected" in image_path.parent.name else "test"
            name = {c.claim_id: c for c in load_claims(part, settings.CLAIMS_DIR)}[name].receipt_id
        return Extraction(receipt_id="", image_sha256="", method=self.method, raw="",
                          receipt=self.targets[name], failure="none", latency_ms=1000)


@pytest.fixture
def examples(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[Example]:
    found = make_examples(tmp_path, 30, part="test")
    for name, value in {"ROOT": tmp_path, "DATA_CACHE": tmp_path / "cache",
                        "CLAIMS_DIR": tmp_path / "claims",
                        "TEST_TABLES_DIR": tmp_path / "tables",
                        "EXTRACTIONS_DIR": tmp_path / "read"}.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(label_sets, "load_splits", lambda: Splits)
    monkeypatch.setattr("claimgate.data.splits.load", lambda *_, **__: found)
    for module in ("claimgate.evaluate.table", "claimgate.route.replay"):
        monkeypatch.setattr(f"{module}.load", lambda *_, **__: found)
        monkeypatch.setattr(f"{module}.copied_test_receipts", lambda: COPIED)
    monkeypatch.setattr(replay, "saved_threshold", lambda *_: replay.Threshold(0.0))
    monkeypatch.setattr("claimgate.cli.require_pilots", lambda *_: None)
    by_id = {e.receipt_id: e.target for e in found}
    corrections = {}
    for name in FIXED:
        original = {"total": by_id[name].total, "items": [i.model_dump() for i in by_id[name].items]}
        items = [{**i, "name": "Bakso Urat", "price": "77.500"} for i in original["items"]]
        corrections[name] = {"original": original,
                             "corrected": {"total": f"{77500 * len(items):,}", "items": items}}
    label_sets.corrections_path("test").parent.mkdir()
    label_sets.corrections_path("test").write_text(json.dumps({
        "part": "test", "splits_hash": "h", "checked": 30, "corrections": corrections,
        "unreadable": []}))
    return found


def call(*arguments: str) -> str:
    result = CliRunner().invoke(app, [*arguments, "--part", "test", "--purpose", "unit test"])
    assert result.exit_code == 0, result.output
    return result.output


def test_only_the_checked_labels_change(examples: list[Example]) -> None:
    before = [e.model_dump() for e in examples]
    sets = label_sets.label_sets("test", examples)
    assert list(sets) == ["test", "test_corrected"] and sets["test"] == examples
    changed = {a.receipt_id for a, b in zip(sets["test_corrected"], examples, strict=True) if a != b}
    assert changed == set(FIXED)
    assert before == [e.model_dump() for e in examples]
    assert list(label_sets.label_sets("validation", examples)) == ["validation"]

    other = examples[3].model_copy(update={"target": examples[4].target})
    with pytest.raises(SplitError, match="not the one that was checked"):
        label_sets.label_sets("test", [*examples[:3], other, *examples[4:]])
    with pytest.raises(SplitError, match="unknown receipts: r003"):
        label_sets.label_sets("test", examples[4:])


def test_final_tables(examples: list[Example], monkeypatch: pytest.MonkeyPatch) -> None:
    assert "test_corrected: " in call("data", "claims")
    corrected = label_sets.corrected_examples("test", examples)
    assert corrected is not None
    readers = []

    def build(method: str, adapter: Path | None) -> GoldReader:
        version = {"small_adapter": "small_adapter:x", "strong": "strong:x"}.get(method, method)
        readers.append(GoldReader(version, corrected))
        return readers[-1]

    monkeypatch.setattr("claimgate.extract.methods.build", build)
    monkeypatch.setattr("claimgate.extract.strong.check_probe", lambda *_: None)
    for method in ("ocr_rules", "small_base", "small_adapter", "strong"):
        call("extract", "--method", method)

    # Each photo is read once, and the two sets' new photos never mix.
    seen = readers[0].seen
    assert len(seen) == len(set(seen)) and len([p for p in seen if p.stem[0] == "r"]) == 30
    own = {n: {e.receipt_id: e.image_sha256
               for e in load_extractions(settings.EXTRACTIONS_DIR / f"{n}.jsonl").values()}
           for n in ("test", "test_corrected")}
    photos = {c.claim_id: c.image_sha256 for c in load_claims("test_corrected", settings.CLAIMS_DIR)
              if c.claim_id in c.image_path}
    assert own["test_corrected"] == photos and photos
    shared = set(photos) & set(own["test"])
    assert shared and any(own["test"][n] != photos[n] for n in shared)

    fields = call("score")
    assert fields.count("| small_adapter:x | 1.000") == 2  # the corrected labels, read correctly
    assert fields.count("30 receipts") == 2 and fields.count("28 receipts") == 2

    policies = call("replay")
    assert policies.count("# test") == 4 and "Not compared" not in policies
    sections = policies.split("# test_corrected, all receipts")
    row = next(x for x in sections[1].splitlines() if x.startswith("| small_adapter |"))
    assert "| 0.0% (exact" in row and "| 100.0% | 0.0% |" in row
    assert "## Wrong payments by kind of claim" in policies
    assert (settings.TEST_TABLES_DIR / "policies.md").read_text(encoding="utf-8")

    # A photo of the corrected set without its own answer is named, never taken from the other.
    path = settings.EXTRACTIONS_DIR / "test_corrected.jsonl"
    path.write_text("")
    again = call("replay").split("# test_corrected, all receipts")
    assert "Not compared" not in again[0] and "has no answer for" in again[1]
