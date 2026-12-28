"""CORD v2: labels to Receipt, images to PNG. Other modules load receipts via `splits`."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from claimgate import settings
from claimgate.schema import LineItem, Model, Receipt

SPLIT_NAMES = ("train", "validation", "test")

SUB_TOTAL_KEYS = {
    "subtotal": "subtotal_price",
    "tax": "tax_price",
    "service": "service_price",
    "discount": "discount_price",
}
TOTAL_KEYS = {
    "total": "total_price",
    "cash": "cashprice",
    "change": "changeprice",
    "item_count": "menuqty_cnt",
}


class CordRow(Model):
    """One cached receipt, before it is assigned to a part."""

    receipt_id: str
    split: str
    image_path: str
    sha256: str
    phash: str
    target: Receipt


@dataclass
class PrepareReport:
    counts: dict[str, int] = field(default_factory=dict)
    ignored_sub: dict[str, int] = field(default_factory=dict)

    def summary(self) -> str:
        return f"receipts {self.counts}; receipts with ignored menu.sub {self.ignored_sub}"


def _objects(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, dict)]
    return []


def _last(value: Any) -> str | None:
    """Amounts: the last element of a list."""
    if isinstance(value, list):
        value = value[-1] if value else None
    if value is None or isinstance(value, dict):
        return None
    return str(value) or None


def _joined(value: Any) -> str:
    """Names: list elements joined with a space."""
    if isinstance(value, list):
        return " ".join(str(v) for v in value if v and not isinstance(v, dict))
    return "" if value is None or isinstance(value, dict) else str(value)


def _merged(value: Any) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for part in _objects(value):
        merged.update(part)
    return merged


def to_receipt(gt_parse: dict[str, Any]) -> Receipt:
    sub_total, total = _merged(gt_parse.get("sub_total")), _merged(gt_parse.get("total"))
    values = {k: _last(sub_total.get(src)) for k, src in SUB_TOTAL_KEYS.items()}
    values |= {k: _last(total.get(src)) for k, src in TOTAL_KEYS.items()}
    items = [
        LineItem(name=_joined(m.get("nm")), count=_last(m.get("cnt")), price=_last(m.get("price")))
        for m in _objects(gt_parse.get("menu"))
    ]
    return Receipt(items=items, **values)


def has_sub(gt_parse: dict[str, Any]) -> bool:
    return any(m.get("sub") for m in _objects(gt_parse.get("menu")))


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index_path(split: str) -> Path:
    return settings.DATA_CACHE / "cord" / f"{split}.jsonl"


def _cache_row(split: str, folder: Path, index: int, row: dict[str, Any]) -> tuple[CordRow, bool]:
    from claimgate.data.dedup import phash

    receipt_id = f"cord-{split}-{index:04d}"
    path = folder / f"{receipt_id}.png"
    with Image.open(BytesIO(row["image"]["bytes"])) as opened:
        image = opened.convert("RGB")
    if not path.exists():
        unfinished = path.with_suffix(".tmp")
        image.save(unfinished, format="PNG", compress_level=1)
        unfinished.replace(path)
    gt_parse = json.loads(row["ground_truth"])["gt_parse"]
    cached = CordRow(
        receipt_id=receipt_id, split=split, image_path=settings.relative(path),
        sha256=sha256_file(path), phash=phash(image), target=to_receipt(gt_parse),
    )
    return cached, has_sub(gt_parse)


def prepare(workers: int = 8) -> PrepareReport:
    """Download the pinned revision once and cache every image and label."""
    import pyarrow.parquet as pq
    from huggingface_hub import snapshot_download

    source = Path(
        snapshot_download(
            settings.CORD_REPO, repo_type="dataset", revision=settings.CORD_REVISION
        )
    )
    report = PrepareReport()
    for split in SPLIT_NAMES:
        folder = settings.DATA_CACHE / "cord" / split
        folder.mkdir(parents=True, exist_ok=True)
        done: list[tuple[CordRow, bool]] = []
        with ThreadPoolExecutor(workers) as pool:
            for file in sorted(source.glob(f"data/{split}-*.parquet")):
                # Small batches keep memory low; the order of rows is kept.
                for batch in pq.ParquetFile(file).iter_batches(batch_size=32):
                    start = len(done)
                    rows = batch.to_pylist()
                    done += pool.map(
                        partial(_cache_row, split, folder), range(start, start + len(rows)), rows
                    )
        lines = [row.model_dump_json() for row, _ in done]
        index_path(split).write_text("\n".join(lines) + "\n", encoding="utf-8")
        report.counts[split] = len(done)
        report.ignored_sub[split] = sum(ignored for _, ignored in done)
    return report
