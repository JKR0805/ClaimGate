"""Extraction methods by name."""

from pathlib import Path

from claimgate.extract.base import Extractor

# DECIDED in pilot 1: about 1,000 image tokens per receipt.
SMALL_IMAGE_PIXELS = 1_003_520


def build(method: str, adapter: Path | None = None) -> Extractor:
    if (method == "small_adapter") != (adapter is not None):
        raise ValueError("small_adapter needs --adapter, and no other method takes one")
    if method == "ocr_rules":
        from claimgate.extract.ocr_rules import OcrRulesExtractor

        return OcrRulesExtractor()
    if method == "donut":
        from claimgate.extract.donut import DonutExtractor

        return DonutExtractor()
    if method in ("small_base", "small_adapter"):
        from claimgate.extract.small import SmallExtractor
        from claimgate.train.train import adapter_hash

        name = f"{method}:{adapter_hash(adapter)[:12]}" if adapter else method
        return SmallExtractor(name, adapter=adapter, image_max_pixels=SMALL_IMAGE_PIXELS)
    if method == "strong":
        from claimgate.extract.strong import build_strong

        return build_strong()
    raise ValueError(f"unknown method {method!r}")
