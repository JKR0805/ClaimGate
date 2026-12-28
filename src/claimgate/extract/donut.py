"""Baseline: Donut with its published CORD weights.

Its authors may have trained on all 800 training receipts, including the calibration part, so it
is compared with the other methods but never used in the cascade.
"""

import json
import re
import time
from pathlib import Path
from typing import Any

from PIL import Image
from pydantic import ValidationError

from claimgate import settings
from claimgate.data.cord import sha256_file, to_receipt
from claimgate.schema import Extraction, Failure, Receipt

TASK = "<s_cord-v2>"


def parse_tree(tree: Any) -> tuple[Receipt | None, Failure]:
    """Donut answers in CORD's own structure, so the label reader handles it."""
    if isinstance(tree, list):  # several top-level groups become one object
        tree = {k: v for part in tree if isinstance(part, dict) for k, v in part.items()}
    if not isinstance(tree, dict) or not tree:
        return None, "empty"
    if set(tree) <= {"text_sequence"}:
        return None, "invalid_json"
    try:
        return to_receipt(tree), "none"
    except ValidationError:
        return None, "schema"


class DonutExtractor:
    method = "donut"

    def __init__(self) -> None:
        import torch
        from transformers import DonutProcessor, VisionEncoderDecoderModel

        where = {"revision": settings.DONUT_REVISION}
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.processor = DonutProcessor.from_pretrained(settings.DONUT_MODEL, **where)
        self.model = VisionEncoderDecoderModel.from_pretrained(settings.DONUT_MODEL, **where)
        self.model.to(self.device).eval()

    def extract(self, image_path: Path) -> Extraction:
        import torch

        started = time.perf_counter()
        with Image.open(image_path) as opened:
            image = opened.convert("RGB")
        tokenizer = self.processor.tokenizer
        pixels = self.processor(image, return_tensors="pt").pixel_values.to(self.device)
        prompt = tokenizer(TASK, add_special_tokens=False, return_tensors="pt").input_ids
        with torch.inference_mode():
            output = self.model.generate(
                pixels, decoder_input_ids=prompt.to(self.device), do_sample=False, num_beams=1,
                max_length=self.model.decoder.config.max_position_embeddings,
                pad_token_id=tokenizer.pad_token_id, eos_token_id=tokenizer.eos_token_id,
                bad_words_ids=[[tokenizer.unk_token_id]],
            )
        text = tokenizer.decode(output[0], skip_special_tokens=False)
        for token in (tokenizer.eos_token, tokenizer.pad_token):
            text = text.replace(token, "")
        text = re.sub(r"^\s*<s_cord-v2>", "", text).strip()
        tree = self.processor.token2json(text)
        receipt, failure = parse_tree(tree)
        return Extraction(
            receipt_id=image_path.stem, image_sha256=sha256_file(image_path), method=self.method,
            raw=json.dumps(tree, ensure_ascii=False), receipt=receipt, failure=failure,
            output_tokens=int(output.shape[1]), latency_ms=(time.perf_counter() - started) * 1000,
        )
