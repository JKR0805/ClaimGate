"""The extraction prompt and the training target format."""

import hashlib
import json

from claimgate import settings
from claimgate.schema import Receipt

FIELDS = ("subtotal", "tax", "service", "discount", "total", "cash", "change", "item_count")


def extract_prompt(name: str = "extract_v1") -> str:
    return (settings.PROMPTS_DIR / f"{name}.txt").read_text(encoding="utf-8").strip()


def prompt_hash(name: str = "extract_v1") -> str:
    return hashlib.sha256(extract_prompt(name).encode()).hexdigest()


def target_json(receipt: Receipt) -> str:
    """Fixed key order, no empty values, compact, non-ASCII kept."""
    data: dict[str, object] = {}
    items = [
        {k: v for k in ("name", "count", "price") if (v := getattr(item, k))}
        for item in receipt.items
    ]
    if any(items):
        data["items"] = [item for item in items if item]
    data |= {k: v for k in FIELDS if (v := getattr(receipt, k))}
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
