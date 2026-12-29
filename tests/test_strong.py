from pathlib import Path
from typing import Any

import pytest

from claimgate import settings
from claimgate.errors import PriceMissing, StrongModelCheckFailed
from claimgate.extract.strong import (
    METHOD,
    PROBE_RECEIPT,
    StoredStrong,
    check_probe,
    gpu_cost,
    price_entry,
)
from claimgate.schema import Example, Extraction, Receipt


def row(name: str, total: str = "1", method: str = METHOD, **values: Any) -> Extraction:
    return Extraction(receipt_id=name, image_sha256=f"linux-{name}-{total}", method=method,
                      raw="{}", receipt=Receipt(total=total),
                      **{"failure": "none", "latency_ms": 12_000, **values})


def stored(folder: Path, *rows: Extraction) -> StoredStrong:
    path = folder / "e.jsonl"
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows), encoding="utf-8")
    return StoredStrong([path])


def test_lookup_is_by_name_and_method(tmp_path: Path) -> None:
    strong = stored(tmp_path, row("r1", "5"), row("r1", "9", method="small_base"))
    found = strong.extract(Path("elsewhere/r1.png"))
    assert found.receipt is not None and found.receipt.total == "5"
    assert found.latency_ms == 12_000  # the time on the GPU, not of the lookup


def test_missing_result_is_a_failure(tmp_path: Path) -> None:
    missing = stored(tmp_path, row("r1")).extract(Path("CLM-1.jpg"))  # a new photo of r1
    assert missing.failure == "error" and missing.receipt is None


def test_failed_call_never_hides_an_answer(tmp_path: Path) -> None:
    broken = row("r1", "0", failure="error").model_copy(update={"receipt": None})
    assert stored(tmp_path, row("r1", "5"), broken).extract(Path("r1.png")).failure == "none"


def test_probe() -> None:
    examples = [
        Example(receipt_id=i, part="validation", image_path="x", sha256="", phash="0",
                target=Receipt(total=total))
        for i, total in (("other", "1"), (PROBE_RECEIPT, "57.200"))
    ]
    check_probe(None, examples, lambda *_: "57,200")
    for wrong in ("51,636", "I can't read it", ""):
        with pytest.raises(StrongModelCheckFailed):
            check_probe(None, examples, lambda *_, answer=wrong: answer)


def test_gpu_prices(tmp_path: Path) -> None:
    for model in (settings.SMALL_MODEL, settings.STRONG_MODEL):
        assert price_entry(model, allow_unpriced=False)["gpu"] == "L4"
    assert gpu_cost(3_600_000, {"usd_per_gpu_hour": 0.5}) == 0.5
    (tmp_path / "2026-01-01.yaml").write_text("models: {m: {}, n: {usd_per_gpu_hour: 1}}")
    for model in ("m", "n"):
        with pytest.raises(PriceMissing):
            price_entry(model, allow_unpriced=True, folder=tmp_path)
