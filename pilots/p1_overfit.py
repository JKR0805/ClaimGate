"""Pilot 1: can the small model learn 16 receipts?"""

import argparse
import time
from pathlib import Path

from common import IMAGE_MAX_PIXELS, ROOT, ensure_data, limit_gpu_memory, mark, save

RECEIPTS = 16
MIN_F1 = 0.95
MAX_MINUTES = 60.0
FULL_EXAMPLES = 600 * 3
FULL_VALIDATION = 100 * 3


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-steps", type=int, help="a short trial instead of 480 steps")
    parser.add_argument("--image-max-pixels", type=int, default=IMAGE_MAX_PIXELS)
    parser.add_argument("--learning-rate", type=float, default=1e-4)
    parser.add_argument("--out", type=Path, default=ROOT / "out" / "p1")
    args = parser.parse_args()

    ensure_data()
    import torch

    from claimgate.data import splits
    from claimgate.extract.prompt import extract_prompt
    from claimgate.extract.small import load_processor
    from claimgate.settings import PILOT_RUNS
    from claimgate.train.collate import IGNORE
    from claimgate.train.config import TrainConfig
    from claimgate.train.train import encode_example, evaluate, train

    limit_gpu_memory()
    examples = splits.load("train")[:RECEIPTS]
    config = TrainConfig(
        run_name="p1_overfit", n_train=RECEIPTS, epochs=30, batch_size=1, grad_accum=1,
        max_steps=args.max_steps, image_max_pixels=args.image_max_pixels,
        learning_rate=args.learning_rate,
    )

    # Before spending time: the trained tokens must be exactly the answer, and must fit.
    processor = load_processor(config.base_model, config.base_revision, config.image_max_pixels)
    longest = 0
    for number, example in enumerate(examples):
        encoded, _ = encode_example(processor, example, extract_prompt(), config.max_length)
        answer = [t for t in encoded.labels if t != IGNORE]
        longest = max(longest, len(answer))
        if number == 0:
            print("trained text of the first receipt:", processor.tokenizer.decode(answer))
    print(f"longest answer: {longest} tokens (limit {config.max_new_tokens})", flush=True)
    if longest > config.max_new_tokens:
        raise SystemExit("an answer does not fit in max_new_tokens")

    def show(step: int, loss: float, seconds: float) -> None:
        if step <= 5 or step % 20 == 0:
            peak = torch.cuda.max_memory_reserved() / 2**30 if torch.cuda.is_available() else 0
            print(f"step {step} loss {loss:.4f} {seconds:.2f}s peak {peak:.2f} GB", flush=True)

    model, processor, record = train(config, examples, None, args.out, show)
    started = time.perf_counter()
    scores, outputs = evaluate(model, processor, examples, config.max_new_tokens)
    per_output = (time.perf_counter() - started) / len(examples)

    # Batch size 1 without accumulation, so one step is one receipt.
    training_minutes = record["seconds_per_step"] * FULL_EXAMPLES / 60
    validation_minutes = per_output * FULL_VALIDATION / 60
    valid = sum(o["failure"] == "none" for o in outputs)
    on_l4 = "L4" in record["gpu"]
    result = {
        "pilot": 1, "trial": args.max_steps is not None, "gpu": record["gpu"],
        "valid_outputs": f"{valid}/{len(examples)}", "micro_f1": scores.micro.f1,
        "scores": scores.as_dict(), "peak_memory_gb": record["peak_memory_gb"],
        "seconds_per_step": record["seconds_per_step"], "steps": record["steps"],
        "seconds_per_generated_receipt": round(per_output, 2),
        "estimate_minutes_training_600x3": round(training_minutes, 1),
        "estimate_minutes_validation_100x3": round(validation_minutes, 1),
        "losses": record["losses"], "run": record["config"], "outputs": outputs,
        "adapter_hash": record["adapter_hash"], "versions": record["versions"],
    }
    name = "p1_trial.json" if args.max_steps is not None else "p1.json"
    save(PILOT_RUNS, name, result)
    save(args.out, name, result)

    total = training_minutes + validation_minutes
    fast = total <= MAX_MINUTES if on_l4 else None
    print(f"\nPILOT 1 on {record['gpu']}, {record['steps']} steps")
    print(f"  valid outputs {valid}/{len(examples)}: {mark(valid == len(examples))}")
    print(f"  micro F1 {scores.micro.f1:.4f} (at least {MIN_F1}): {mark(scores.micro.f1 >= MIN_F1)}")
    print(f"  peak memory {record['peak_memory_gb']} GB, {record['seconds_per_step']} s per step")
    print(f"  full run estimate: {training_minutes:.0f} min training + {validation_minutes:.0f} "
          f"min validation: {mark(fast)}")
    if not on_l4:
        print("  The time mark still needs a measurement on an L4.")
    learned = valid == len(examples) and scores.micro.f1 >= MIN_F1
    suggestion = "pass" if learned and fast else "open: L4 time" if learned and fast is None \
        else "not a pass"
    print(f"  Suggested: {suggestion}. You decide, in docs/pilots.yaml.")


if __name__ == "__main__":
    main()
