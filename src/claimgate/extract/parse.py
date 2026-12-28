"""Model output to a Receipt, or a typed failure. Nothing is ever dropped silently."""

import json
from typing import Any

from pydantic import ValidationError

from claimgate.schema import Failure, LineItem, Receipt

_ITEM_KEYS = set(LineItem.model_fields)
_RECEIPT_KEYS = set(Receipt.model_fields)


def _clean(value: Any) -> Any:
    if isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return str(value)
    if value == "":
        return None
    return value


def parse_receipt(raw: str) -> tuple[Receipt | None, Failure]:
    if not raw.strip():
        return None, "empty"
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        return None, "invalid_json"
    try:
        # Keep numbers exactly as written: 25.000 must not become 25.0.
        loaded = json.loads(raw[start : end + 1], parse_float=str, parse_int=str)
    except (json.JSONDecodeError, RecursionError):
        return None, "invalid_json"
    data = {k: _clean(v) for k, v in loaded.items() if k in _RECEIPT_KEYS}
    items = data.get("items")
    if items is None:
        data["items"] = []
    elif isinstance(items, dict):
        data["items"] = [items]
    if isinstance(data["items"], list):
        data["items"] = [
            {k: _clean(v) for k, v in item.items() if k in _ITEM_KEYS}
            if isinstance(item, dict)
            else item
            for item in data["items"]
        ]
    try:
        return Receipt.model_validate(data), "none"
    except ValidationError:
        return None, "schema"
