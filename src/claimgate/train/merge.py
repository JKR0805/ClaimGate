"""Merge an adapter into the model, and check that the outputs stay the same."""

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from claimgate.errors import TrainingGuardError
from claimgate.extract.methods import SMALL_IMAGE_PIXELS
from claimgate.schema import Example
from claimgate.settings import resolve


def differing_receipts(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Receipts whose raw output changed."""
    if set(before) != set(after):
        raise ValueError("both sides need the same receipts")
    return sorted(r for r in before if before[r] != after[r])


def _outputs(extractor: Any, examples: Sequence[Example]) -> dict[str, str]:
    from claimgate.extract.small import generate

    found = {}
    for e in examples:
        with Image.open(resolve(e.image_path)) as opened:
            image = opened.convert("RGB")
        found[e.receipt_id], _, _ = generate(
            extractor.model, extractor.processor, image, extractor.prompt, extractor.max_new_tokens
        )
    return found


def merge_and_compare(adapter: Path, examples: Sequence[Example], out: Path) -> list[str]:
    """Saves the merged model and every changed output. Returns the changed receipts."""
    if any(e.part != "validation" for e in examples):
        raise TrainingGuardError("merging is checked on validation receipts only")
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty")
    from claimgate.extract.small import SmallExtractor
    from claimgate.train.train import adapter_hash

    extractor = SmallExtractor("merge", adapter=adapter, image_max_pixels=SMALL_IMAGE_PIXELS)
    before = _outputs(extractor, examples)
    extractor.model = extractor.model.merge_and_unload()
    after = _outputs(extractor, examples)
    extractor.model.save_pretrained(out)
    extractor.processor.save_pretrained(out)
    differing = differing_receipts(before, after)
    record = {
        "adapter_hash": adapter_hash(adapter), "compared": sorted(before),
        "differing": {r: {"adapter": before[r], "merged": after[r]} for r in differing},
    }
    (out / "merge.json").write_text(
        json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    return differing
