"""The strong model (Qwen3-VL-8B): batches on a rented GPU, and lookup of their results."""

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import yaml
from PIL import Image

from claimgate import settings
from claimgate.errors import PriceMissing, StrongModelCheckFailed
from claimgate.extract.base import Extractor, answers_by_name
from claimgate.extract.prompt import extract_prompt
from claimgate.normalize.money import normalize_money
from claimgate.schema import Example, Extraction

MAX_PIXELS = 2_000_000
MAX_NEW_TOKENS = 4096
METHOD = f"strong:{settings.STRONG_MODEL}"

# Asked before every batch. This receipt shows one total only. Others print a "total" before tax
# and a "grand total" after it, and then the question has two fair answers.
PROBE_RECEIPT = "cord-validation-0051"
QUESTION = "What is the total amount printed on this receipt? Reply with the number only."


def price_entry(model: str, allow_unpriced: bool, folder: Path | None = None) -> dict[str, Any]:
    """The newest dated price of a model."""
    files = sorted((folder or settings.PRICES_DIR).glob("*.yaml"))
    if not files:
        raise PriceMissing("There is no price file.")
    entry = (yaml.safe_load(files[-1].read_text(encoding="utf-8"))["models"] or {}).get(model)
    if entry is None:
        raise PriceMissing(f"{model} has no entry in {files[-1].name}.")
    if entry.get("unpriced"):
        if not allow_unpriced:
            raise PriceMissing(f"{model} is marked unpriced, which only the pilots may use.")
    elif missing := {"usd_per_gpu_hour", "gpu", "source", "date"} - set(entry):
        raise PriceMissing(f"the price of {model} has no {', '.join(sorted(missing))}.")
    return dict(entry)


def gpu_cost(latency_ms: float, entry: dict[str, Any]) -> float:
    """USD for the time one call kept the GPU busy."""
    return latency_ms / 3_600_000 * float(entry["usd_per_gpu_hour"])


def build_strong() -> Extractor:
    """The model itself. It needs more than 8 GB of GPU memory."""
    from claimgate.extract.small import SmallExtractor

    price_entry(settings.STRONG_MODEL, allow_unpriced=False)
    return SmallExtractor(
        METHOD, model_id=settings.STRONG_MODEL, revision=settings.STRONG_REVISION,
        max_new_tokens=MAX_NEW_TOKENS, image_max_pixels=MAX_PIXELS,
        keep_probs=False,
    )


def ask_total(extractor: Any, image_path: Path) -> str:
    from claimgate.extract.small import generate

    with Image.open(image_path) as opened:
        image = opened.convert("RGB")
    return generate(extractor.model, extractor.processor, image, QUESTION, 64)[0]


def transcribe(extractor: Any, image_path: Path) -> str:
    """All visible text in a photo, for the agent. The policy engine never reads it."""
    from claimgate.extract.small import generate

    with Image.open(image_path) as opened:
        image = opened.convert("RGB")
    prompt = extract_prompt("transcript_v1")
    return generate(extractor.model, extractor.processor, image, prompt, MAX_NEW_TOKENS)[0]


def check_probe(
    extractor: Any, examples: Iterable[Example], ask: Callable[[Any, Path], str] = ask_total
) -> None:
    """Stop before a batch if the model can't read one known total."""
    probe = next(e for e in examples if e.receipt_id == PROBE_RECEIPT)
    answer = ask(extractor, settings.resolve(probe.image_path))
    read = normalize_money(answer)
    if read is None or read != normalize_money(probe.target.total):
        raise StrongModelCheckFailed(
            f"the strong model read {answer!r}, not {probe.target.total!r}"
        )


class StoredStrong:
    """Returns results a batch has stored. Colab can't serve requests, so nothing runs live.

    Found by file name and not by image hash, because the bytes of a PNG differ between
    machines. For a receipt the name is its ID. A re-photographed duplicate is named after its
    claim and must be stored under that name, so it never gets the original photo's answer.
    """

    method = METHOD

    def __init__(self, files: Iterable[Path]) -> None:
        self.price = price_entry(settings.STRONG_MODEL, allow_unpriced=False)
        self._stored = answers_by_name(files).get(METHOD, {})

    def extract(self, image_path: Path) -> Extraction:
        """`latency_ms` is the time on the GPU, which the cost is based on."""
        stored = self._stored.get(image_path.stem)
        if stored is not None:
            return stored
        return Extraction(
            receipt_id=image_path.stem, image_sha256="", method=METHOD, raw="",
            receipt=None, failure="error",
        )
