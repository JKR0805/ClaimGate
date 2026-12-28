"""Shared pilot helpers. Pilots write measurements only; they never edit docs/pilots.yaml."""

import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
_LOCAL_HUB = ROOT / "data_cache" / "hub"
if _LOCAL_HUB.is_dir():  # an optional copy of the model on the internal drive
    os.environ.setdefault("HF_HUB_CACHE", str(_LOCAL_HUB))

# DECIDED in pilot 1 (task 0.4): about 1,000 image tokens per receipt.
IMAGE_MAX_PIXELS = 1_003_520


def save(folder: Path, name: str, data: dict[str, Any]) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    data = {"written_at": datetime.now(UTC).isoformat(timespec="seconds"), **data}
    path = folder / name
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return path


def limit_gpu_memory(share: float = 0.95) -> None:
    """Fail when the GPU is full. Windows would otherwise spill into RAM and crawl."""
    import torch

    if torch.cuda.is_available():
        torch.cuda.set_per_process_memory_fraction(share)


def ensure_data() -> None:
    """Prepare CORD where it is missing, for example on a rented machine."""
    from claimgate.data.cord import index_path, prepare

    if not index_path("train").is_file():
        print(prepare().summary(), flush=True)


def mark(passed: bool | None) -> str:
    return {True: "meets the mark", False: "MISSES the mark", None: "NOT MEASURED"}[passed]
