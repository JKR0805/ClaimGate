"""Baseline: Tesseract words grouped into lines, then keyword rules. No learning."""

import os
import re
import shutil
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
from PIL import Image, ImageFilter

from claimgate.data.cord import sha256_file
from claimgate.normalize.money import normalize_money
from claimgate.schema import Extraction, LineItem, Receipt

METHOD = "ocr_rules"
# Chosen on 80 training receipts, though the settings tried differed little.
LONG_SIDE = 2600
MIN_CONFIDENCE = 30.0
MIN_PRICE = 100  # smaller numbers beside a name are counts or OCR noise
WINDOWS_PATH = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")

# The amount that ends a line. "25000" without separators is common, so it counts too.
AMOUNT = re.compile(
    r"(?<![\d.,])(?:rp\.?\s*)?-?(?:\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{2})?$", re.IGNORECASE
)
KEYWORDS: dict[str, tuple[str, ...]] = {
    "subtotal": ("subtotal", "sub total", "sub-total", "subttl", "sub ttl"),
    "tax": ("tax", "pajak", "pb1", "ppn"),
    "service": ("service", "servis", "svc"),
    "discount": ("disc", "diskon"),
    "change": ("change", "kembali"),
    "cash": ("cash", "tunai", "bayar"),
    "total": ("grand total", "total", "ttl"),
}
NOT_TOTAL = ("sub", "qty", "item")
_LEADING_COUNT = re.compile(r"^(\d{1,3})\s*(?:[xX]\s+|\s+)(?=\D)")
_TRAILING = re.compile(r"(?:\s+(?:[@#]?\s*[\d.,]+|[xX@]))+$")


class Line(NamedTuple):
    text: str
    top: float  # from 0 at the top of the photo to 1 at the bottom


def _amount(text: str) -> tuple[str, str] | None:
    """The amount ending a line and the text before it."""
    # OCR often adds specks after the last number, and spaces inside it.
    kept = re.sub(r"(?<=\d)\s*([.,])\s*(?=\d{3}(?!\d))", r"\1", text.strip())
    kept = re.sub(r"[^\w)]+$", "", kept)
    kept = re.sub(r"(?<=\d)\s+[a-zA-Z]{1,2}$", "", kept)
    found = AMOUNT.search(kept)
    return (found.group(), kept[: found.start()].strip()) if found else None


def _field(text: str) -> str | None:
    lowered = text.lower()
    for name, words in KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(w)}", lowered) for w in words):
            if name == "total" and any(w in lowered for w in NOT_TOTAL):
                return "other"
            return name
    return None


def _item(name: str, price: str) -> LineItem | None:
    count = None
    if found := _LEADING_COUNT.match(name):
        count, name = found.group(1), name[found.end():]
    name = _TRAILING.sub("", name).strip(" -:.*'\"|")
    return LineItem(name=name, count=count, price=price) if re.search(r"[A-Za-z]{2}", name) else None


def parse_lines(lines: Sequence[Line]) -> Receipt:
    values: dict[str, str] = {}
    items: list[LineItem] = []
    body = True  # items are above the first subtotal or total line
    for line in lines:
        name = _field(line.text)
        if name in ("subtotal", "total"):
            body = False
        found = _amount(line.text)
        if found is None:
            continue
        amount, before = found
        if name is None:
            large = (normalize_money(amount) or 0) >= MIN_PRICE
            if body and large and (item := _item(before, amount)):
                items.append(item)
        elif name != "other":
            values[name] = amount  # the last line with the keyword wins
    if "total" not in values:
        lower = [f[0] for x in lines if x.top >= 0.5 and (f := _amount(x.text))]
        largest = max(lower, key=lambda a: normalize_money(a) or 0, default="")
        if (normalize_money(largest) or 0) >= MIN_PRICE:
            values["total"] = largest
    return Receipt(items=items, **values)


def group_words(data: dict[str, list[Any]], height: int) -> list[Line]:
    """Tesseract's word table to lines of text."""
    lines: dict[tuple[int, int, int], list[int]] = {}
    for i, text in enumerate(data["text"]):
        if str(text).strip() and float(data["conf"][i]) >= MIN_CONFIDENCE:
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            lines.setdefault(key, []).append(i)
    found = [
        Line(" ".join(str(data["text"][i]) for i in sorted(words, key=lambda i: data["left"][i])),
             min(data["top"][i] for i in words) / height)
        for words in lines.values()
    ]
    return sorted(found, key=lambda line: line.top)


def flatten(image: Image.Image) -> Image.Image:
    """Enlarge, then divide by the blurred background to remove shadows."""
    grey = image.convert("L")
    scale = LONG_SIDE / max(grey.size)
    grey = grey.resize((max(1, round(grey.width * scale)), max(1, round(grey.height * scale))))
    small = grey.resize((max(1, grey.width // 16), max(1, grey.height // 16)))
    background = small.filter(ImageFilter.GaussianBlur(6)).resize(grey.size)
    share = np.asarray(grey, float) / np.maximum(np.asarray(background, float), 1)
    return Image.fromarray((np.clip(share, 0, 1.05) / 1.05 * 255).astype("uint8"))


def _engine() -> Any:
    import pytesseract

    if shutil.which("tesseract") is None and WINDOWS_PATH.is_file():
        pytesseract.pytesseract.tesseract_cmd = str(WINDOWS_PATH)
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    return pytesseract


class OcrRulesExtractor:
    method = METHOD

    def __init__(self) -> None:
        self.engine = _engine()

    def read(self, image_path: Path) -> list[Line]:
        with Image.open(image_path) as opened:
            image = flatten(opened)
        data = self.engine.image_to_data(
            image, config="--psm 6", output_type=self.engine.Output.DICT
        )
        return group_words(data, image.height)

    def extract(self, image_path: Path) -> Extraction:
        started = time.perf_counter()
        lines = self.read(image_path)
        return Extraction(
            receipt_id=image_path.stem, image_sha256=sha256_file(image_path), method=self.method,
            raw="\n".join(line.text for line in lines),
            receipt=parse_lines(lines) if lines else None, failure="none" if lines else "empty",
            latency_ms=(time.perf_counter() - started) * 1000,
        )
