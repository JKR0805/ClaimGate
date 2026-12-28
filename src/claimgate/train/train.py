"""LoRA training of the small model."""

import hashlib
import json
import math
import platform
import random
import time
from collections.abc import Callable, Sequence
from importlib.metadata import version
from pathlib import Path
from typing import Any

from PIL import Image

from claimgate import settings
from claimgate.errors import TrainingGuardError
from claimgate.evaluate.fields import FieldScores, score
from claimgate.extract.parse import parse_receipt
from claimgate.extract.prompt import extract_prompt, prompt_hash, target_json
from claimgate.extract.small import encode_prompt, generate, load_model, load_processor
from claimgate.schema import Example
from claimgate.train.collate import Encoded, collate, join
from claimgate.train.config import TrainConfig

WARMUP_SHARE = 0.05


def guard(examples: Sequence[Example]) -> None:
    """Refuse anything outside the train part."""
    wrong = sorted({e.part for e in examples if e.part != "train"})
    if wrong:
        raise TrainingGuardError(f"training was given examples from {wrong}")
    if not examples:
        raise TrainingGuardError("training was given no examples")


def resolve_targets(names: Sequence[str], endings: Sequence[str], exclude: Sequence[str]) -> list[str]:
    """Full module names to adapt, matched by their last part."""
    found = [
        n for n in names
        if n.rsplit(".", 1)[-1] in endings and not any(x in n for x in exclude)
    ]
    if not found:
        raise ValueError("no target modules matched")
    return found


def learning_rate_factor(step: int, total: int) -> float:
    """Linear warm-up, then cosine decay to zero."""
    warmup = max(1, round(total * WARMUP_SHARE))
    if step < warmup:
        return (step + 1) / warmup
    return 0.5 * (1 + math.cos(math.pi * (step - warmup) / max(1, total - warmup)))


def total_steps(config: TrainConfig, n_examples: int) -> int:
    if config.max_steps is not None:
        return config.max_steps
    batches = math.ceil(n_examples / config.batch_size)
    return math.ceil(batches / config.grad_accum) * config.epochs


def encode_example(
    processor: Any, example: Example, prompt: str, max_length: int
) -> tuple[Encoded, dict[str, Any]]:
    """Token IDs with labels, and the image tensors."""
    with Image.open(settings.resolve(example.image_path)) as opened:
        encoded = encode_prompt(processor, opened.convert("RGB"), prompt)
    # The answer ends with the end-of-turn token, so the model learns to stop.
    answer = target_json(example.target) + processor.tokenizer.eos_token
    answer_ids = processor.tokenizer(answer, add_special_tokens=False)["input_ids"]
    joined = join(encoded["input_ids"][0].tolist(), answer_ids, max_length)
    extra = {k: encoded[k] for k in ("pixel_values", "image_grid_thw")}
    if "mm_token_type_ids" in encoded:
        kinds = encoded["mm_token_type_ids"][0].tolist()
        extra["mm_token_type_ids"] = kinds + [0] * len(answer_ids)
    return joined, extra


def make_batch(processor: Any, rows: Sequence[tuple[Encoded, dict[str, Any]]]) -> dict[str, Any]:
    import torch

    from claimgate.train.collate import pad

    tokenizer = processor.tokenizer
    batch: dict[str, Any] = {
        k: torch.tensor(v) for k, v in collate([r[0] for r in rows], tokenizer.pad_token_id).items()
    }
    for key in ("pixel_values", "image_grid_thw"):
        batch[key] = torch.cat([r[1][key] for r in rows])
    if "mm_token_type_ids" in rows[0][1]:
        batch["mm_token_type_ids"] = torch.tensor(
            pad([r[1]["mm_token_type_ids"] for r in rows], 0)
        )
    return batch


def evaluate(
    model: Any, processor: Any, examples: Sequence[Example], max_new_tokens: int
) -> tuple[FieldScores, list[dict[str, Any]]]:
    """Generate on each example and score the fields."""
    model.eval()
    prompt = extract_prompt()
    predictions, records = {}, []
    for example in examples:
        with Image.open(settings.resolve(example.image_path)) as opened:
            image = opened.convert("RGB")
        raw, tokens, _ = generate(model, processor, image, prompt, max_new_tokens)
        receipt, failure = parse_receipt(raw)
        predictions[example.receipt_id] = receipt
        records.append({
            "receipt_id": example.receipt_id, "failure": failure, "tokens": len(tokens),
            "raw": raw, "target": target_json(example.target),
        })
    return score({e.receipt_id: e.target for e in examples}, predictions), records


def adapter_hash(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(folder.glob("adapter_*")):
        digest.update(path.name.encode() + path.read_bytes())
    return digest.hexdigest()


def train(
    config: TrainConfig,
    examples: Sequence[Example],
    validation: Sequence[Example] | None,
    out: Path,
    on_step: Callable[[int, float, float], None] | None = None,
) -> tuple[Any, Any, dict[str, Any]]:
    """Train an adapter. Returns the model, the processor and the run record.

    With `validation`, the epoch with the best validation micro F1 is kept. Pilot 1 passes
    None and scores its own receipts.
    """
    guard(examples)
    chosen = list(examples[: config.n_train])

    import torch
    from peft import LoraConfig, get_peft_model

    random.seed(config.seed)
    torch.manual_seed(config.seed)
    out.mkdir(parents=True, exist_ok=True)
    prompt = extract_prompt()
    processor = load_processor(config.base_model, config.base_revision, config.image_max_pixels)
    base = load_model(config.base_model, config.base_revision)
    linear = [n for n, m in base.named_modules() if isinstance(m, torch.nn.Linear)]
    targets = resolve_targets(linear, config.target_modules, config.exclude_substrings)
    (out / "target_modules.json").write_text(json.dumps(targets, indent=1), encoding="utf-8")

    base.activation_checkpointing_enable(activation_checkpointing_kwargs={"use_reentrant": False})
    base.enable_input_require_grads()
    model = get_peft_model(base, LoraConfig(
        r=config.lora_r, lora_alpha=config.lora_alpha, lora_dropout=config.lora_dropout,
        target_modules=targets, bias="none",
    ))
    weights = [p for p in model.parameters() if p.requires_grad]
    for p in weights:
        p.data = p.data.float()  # adapter in 32-bit, base in 16-bit
    optimiser = torch.optim.AdamW(weights, lr=config.learning_rate, weight_decay=0.0)
    steps = total_steps(config, len(chosen))
    per_epoch = max(1, math.ceil(math.ceil(len(chosen) / config.batch_size) / config.grad_accum))
    interval = max(1, steps // config.epochs) if config.max_steps is not None else per_epoch
    device = model.device
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats()

    rng = random.Random(config.seed)
    history: list[dict[str, Any]] = []
    best: tuple[float, int] | None = None
    losses: list[float] = []
    step_seconds: list[float] = []
    step = 0
    while step < steps:
        order = list(chosen)
        rng.shuffle(order)
        batches = [
            order[i : i + config.batch_size] for i in range(0, len(order), config.batch_size)
        ]
        for start in range(0, len(batches), config.grad_accum):
            if step >= steps:
                break
            began = time.perf_counter()
            model.train()
            group = batches[start : start + config.grad_accum]
            for param_group in optimiser.param_groups:
                param_group["lr"] = config.learning_rate * learning_rate_factor(step, steps)
            loss_sum = 0.0
            for examples_in_batch in group:
                rows = [
                    encode_example(processor, e, prompt, config.max_length)
                    for e in examples_in_batch
                ]
                batch = {k: v.to(device) for k, v in make_batch(processor, rows).items()}
                with torch.autocast(
                    device.type, dtype=torch.bfloat16, enabled=device.type == "cuda"
                ):
                    loss = model(**batch, use_cache=False).loss / len(group)
                if not torch.isfinite(loss):
                    raise RuntimeError(f"loss is not finite at step {step}")
                loss.backward()
                loss_sum += float(loss.detach())
            torch.nn.utils.clip_grad_norm_(weights, 1.0)
            optimiser.step()
            optimiser.zero_grad(set_to_none=True)
            step += 1
            losses.append(loss_sum)
            step_seconds.append(time.perf_counter() - began)
            if on_step:
                on_step(step, loss_sum, step_seconds[-1])
            if validation and (step % interval == 0 or step == steps):
                scores, outputs = evaluate(model, processor, validation, config.max_new_tokens)
                # Kept so that two settings can be compared receipt by receipt.
                (out / f"validation_{step:04d}.json").write_text(
                    json.dumps(outputs, indent=1, ensure_ascii=False), encoding="utf-8"
                )
                history.append({"step": step, "validation": scores.as_dict()})
                if best is None or scores.micro.f1 > best[0]:
                    best = (scores.micro.f1, step)
                    model.save_pretrained(out / "adapter")
    if best is None:
        model.save_pretrained(out / "adapter")

    record: dict[str, Any] = {
        "config": config.model_dump(),
        "dataset_revision": settings.CORD_REVISION,
        "receipts": [e.receipt_id for e in chosen],
        "prompt_hash": prompt_hash(),
        "versions": {n: version(n) for n in ("torch", "transformers", "peft")},
        "python": platform.python_version(),
        "gpu": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
        "peak_memory_gb": round(torch.cuda.max_memory_reserved() / 2**30, 2)
        if device.type == "cuda" else None,
        "steps": steps,
        "seconds_per_step": round(sum(step_seconds) / len(step_seconds), 3),
        "train_seconds": round(sum(step_seconds), 1),
        "losses": [round(x, 5) for x in losses],
        "validation_history": history,
        "best_step": best[1] if best else steps,
        "adapter_hash": adapter_hash(out / "adapter"),
    }
    (out / "run.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    return model, processor, record
