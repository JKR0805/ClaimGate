"""The small local model (Qwen3-VL-2B), with an optional adapter or merged model."""

import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from PIL import Image

from claimgate import settings
from claimgate.data.cord import sha256_file
from claimgate.extract.parse import parse_receipt
from claimgate.extract.prompt import extract_prompt
from claimgate.route.confidence import field_probs
from claimgate.schema import Extraction


class Token(NamedTuple):
    text: str
    prob: float


def split_tokens(
    ids: Sequence[int], probs: Sequence[float], decode: Callable[[list[int]], str]
) -> list[Token]:
    """Token texts that add up to the whole text.

    A character such as an accent can take several tokens. The last of them gets the character
    and the others get no text.
    """
    tokens, waiting = [], list[int]()
    for number, (i, p) in enumerate(zip(ids, probs, strict=True), start=1):
        waiting.append(i)
        text = decode(waiting)
        if text.endswith("\ufffd") and number < len(ids):
            tokens.append(Token("", p))
        else:
            tokens.append(Token(text, p))
            waiting = []
    return tokens


def load_processor(
    model_id: str = settings.SMALL_MODEL,
    revision: str | None = settings.SMALL_REVISION,
    image_max_pixels: int | None = None,
) -> Any:
    from transformers import AutoProcessor

    processor = AutoProcessor.from_pretrained(model_id, revision=revision)
    if image_max_pixels is not None:
        # For this processor `longest_edge` is the largest number of pixels, not a side.
        size = dict(processor.image_processor.size)
        size["longest_edge"] = image_max_pixels
        size["shortest_edge"] = min(size["shortest_edge"], image_max_pixels)
        processor.image_processor.size = size
    return processor


def load_model(
    model_id: str = settings.SMALL_MODEL, revision: str | None = settings.SMALL_REVISION
) -> Any:
    import torch
    from transformers import AutoModelForImageTextToText

    device = "cuda" if torch.cuda.is_available() else "cpu"
    if device == "cuda" and torch.cuda.is_bf16_supported():
        dtype = torch.bfloat16
    else:
        dtype = torch.float16 if device == "cuda" else torch.float32
    # use_kernels would fetch unpinned accelerator code from the Hub at load time.
    return AutoModelForImageTextToText.from_pretrained(
        model_id, revision=revision, dtype=dtype, device_map={"": device}, use_kernels=False
    )


def encode_prompt(processor: Any, image: Image.Image, prompt: str) -> Any:
    """Tensors for one image and prompt, ending where the assistant's answer starts."""
    messages = [
        {
            "role": "user",
            "content": [{"type": "image", "image": image}, {"type": "text", "text": prompt}],
        }
    ]
    return processor.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True, return_dict=True,
        return_tensors="pt",
    )


def generate(
    model: Any, processor: Any, image: Image.Image, prompt: str, max_new_tokens: int
) -> tuple[str, list[Token], int]:
    """Greedy decoding. Returns the text, each new token with its probability, prompt length."""
    import torch
    from transformers import LogitsProcessorList

    probs: list[float] = []

    def record(_ids: Any, scores: Any) -> Any:
        # Greedy decoding picks the largest score, so its probability is the token's.
        # Keeping every step's full vocabulary instead would need about 1 GB.
        probs.append(float(scores[0].float().softmax(-1).max()))
        return scores

    inputs = encode_prompt(processor, image, prompt).to(model.device)
    length = int(inputs["input_ids"].shape[1])
    with torch.inference_mode():
        output = model.generate(
            **inputs, max_new_tokens=max_new_tokens, use_cache=True, do_sample=False,
            temperature=None, top_p=None, top_k=None, logits_processor=LogitsProcessorList([record]),
        )
    new_ids = output[0][length:].tolist()
    tokenizer = processor.tokenizer
    special = set(tokenizer.all_special_ids)
    kept = [(i, p) for i, p in zip(new_ids, probs, strict=True) if i not in special]
    tokens = split_tokens([i for i, _ in kept], [p for _, p in kept], tokenizer.decode)
    return tokenizer.decode(new_ids, skip_special_tokens=True), tokens, length


class SmallExtractor:
    def __init__(
        self,
        method: str = "small_base",
        adapter: Path | None = None,
        model: Any = None,
        processor: Any = None,
        model_id: str = settings.SMALL_MODEL,
        revision: str | None = settings.SMALL_REVISION,
        max_new_tokens: int = 1536,
        image_max_pixels: int | None = None,
        keep_probs: bool = True,
    ) -> None:
        self.method, self.keep_probs = method, keep_probs
        self.max_new_tokens = max_new_tokens
        self.prompt = extract_prompt()
        self.processor = processor or load_processor(model_id, revision, image_max_pixels)
        self.model = model or load_model(model_id, revision)
        if adapter is not None:
            from peft import PeftModel

            self.model = PeftModel.from_pretrained(self.model, str(adapter))
        self.model.eval()
        self.last_tokens: list[Token] = []

    def extract(self, image_path: Path) -> Extraction:
        started = time.perf_counter()
        with Image.open(image_path) as opened:
            image = opened.convert("RGB")
        raw, self.last_tokens, length = generate(
            self.model, self.processor, image, self.prompt, self.max_new_tokens
        )
        receipt, failure = parse_receipt(raw)
        return Extraction(
            receipt_id=image_path.stem, image_sha256=sha256_file(image_path),
            method=self.method, raw=raw, receipt=receipt, failure=failure,
            field_probs=field_probs(self.last_tokens, raw) if self.keep_probs else {},
            input_tokens=length, output_tokens=len(self.last_tokens),
            latency_ms=(time.perf_counter() - started) * 1000,
        )
