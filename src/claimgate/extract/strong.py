"""The strong model, reached through LiteLLM."""

import base64
import time
from io import BytesIO
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from claimgate import settings
from claimgate.data.cord import sha256_file
from claimgate.errors import PriceMissing
from claimgate.extract.parse import parse_receipt
from claimgate.extract.prompt import extract_prompt
from claimgate.schema import Extraction, Failure

MAX_PIXELS = 2_000_000


def price_entry(model: str, allow_unpriced: bool, folder: Path | None = None) -> dict[str, Any]:
    """The newest dated price of a model."""
    files = sorted((folder or settings.PRICES_DIR).glob("*.yaml"))
    if not files:
        raise PriceMissing("There is no price file.")
    entry = (yaml.safe_load(files[-1].read_text(encoding="utf-8"))["models"] or {}).get(model)
    if entry is None:
        raise PriceMissing(f"{model} has no entry in {files[-1].name}.")
    if entry.get("unpriced") and not allow_unpriced:
        raise PriceMissing(f"{model} is marked unpriced, which only the pilots may use.")
    return dict(entry)


def encode_image(path: Path) -> str:
    """A JPEG data URL. Phone photos reach 12 megapixels, too large to send as PNG."""
    with Image.open(path) as opened:
        image = opened.convert("RGB")
    scale = (MAX_PIXELS / (image.width * image.height)) ** 0.5
    if scale < 1:
        image = image.resize((round(image.width * scale), round(image.height * scale)))
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=92)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()


class StrongExtractor:
    def __init__(
        self,
        model: str = settings.STRONG_MODEL,
        method: str = "strong",
        timeout: float = 180.0,
        max_tokens: int = 8192,
        allow_unpriced: bool = False,
    ) -> None:
        price_entry(model, allow_unpriced)
        settings.load_env()
        self.model, self.method = model, method
        self.timeout, self.max_tokens = timeout, max_tokens

    def ask(self, image_path: Path, prompt: str) -> tuple[str, int, int]:
        """Answer text, input tokens and output tokens."""
        import litellm

        response = litellm.completion(
            model=self.model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": encode_image(image_path)}},
                ],
            }],
            temperature=0, max_tokens=self.max_tokens, timeout=self.timeout, num_retries=2,
        )
        usage = response.usage
        text = response.choices[0].message.content or ""
        return text, int(usage.prompt_tokens), int(usage.completion_tokens)

    def extract(self, image_path: Path) -> Extraction:
        import litellm

        started = time.perf_counter()
        raw, used, made = "", 0, 0
        failure: Failure
        try:
            raw, used, made = self.ask(image_path, extract_prompt())
            receipt, failure = parse_receipt(raw)
        except litellm.exceptions.Timeout:
            receipt, failure = None, "timeout"
        except Exception:  # noqa: BLE001 - any provider failure is a typed failure
            receipt, failure = None, "error"
        return Extraction(
            receipt_id=image_path.stem, image_sha256=sha256_file(image_path),
            method=self.method, raw=raw, receipt=receipt, failure=failure,
            input_tokens=used, output_tokens=made,
            latency_ms=(time.perf_counter() - started) * 1000,
        )
