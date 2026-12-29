"""Pilot 2: does the strong model fix the small one's errors, and do the rules leave risk?"""

import argparse
import random
from collections import Counter
from pathlib import Path
from typing import Any

from common import IMAGE_MAX_PIXELS, ROOT, ensure_data, limit_gpu_memory, mark, save

RECEIPTS = 50
SEED = 0
QUESTION = "What is the total amount printed on this receipt? Reply with the number only."

# The planned strong model could not be reached with images, so this open one runs on a rented GPU.
LOCAL_STRONG = "Qwen/Qwen3-VL-8B-Instruct"
LOCAL_STRONG_REVISION = "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b"


def is_wrong(gold: Any, read: Any) -> str | None:
    """Why a receipt counts as wrong, or None. Extra items don't count."""
    from claimgate.normalize.money import normalize_money
    from claimgate.policy.match import pair_items, read_items
    from claimgate.schema import ClaimItem

    if read is None:
        return "no valid output"
    if normalize_money(read.total) != normalize_money(gold.total):
        return f"total {read.total!r}, label {gold.total!r}"
    labelled = [
        ClaimItem(name=i.name, price=price)
        for i in gold.items if (price := normalize_money(i.price)) is not None
    ]
    missing = [
        labelled[p.claimed].name for p in pair_items(labelled, read_items(read))
        if p.extracted is None
    ]
    return f"no match for {missing[:3]}" if missing else None


def local_strong(model_id: str, first: Any, receipts: list[Any], out: Path, show: Any) -> None:
    """Read the receipts with a model on this machine's GPU. Stops if it misreads the first."""
    from PIL import Image

    from claimgate.extract.base import run_all
    from claimgate.extract.small import SmallExtractor, generate
    from claimgate.extract.strong import MAX_PIXELS
    from claimgate.normalize.money import normalize_money
    from claimgate.settings import resolve

    limit_gpu_memory()
    extractor = SmallExtractor(
        f"strong:{model_id}", model_id=model_id, max_new_tokens=4096, image_max_pixels=MAX_PIXELS,
        revision=LOCAL_STRONG_REVISION if model_id == LOCAL_STRONG else None,
    )
    with Image.open(resolve(first.image_path)) as opened:
        image = opened.convert("RGB")
    answer, _, _ = generate(extractor.model, extractor.processor, image, QUESTION, 64)
    if normalize_money(answer) != normalize_money(first.target.total):
        raise SystemExit(f"STOP: the strong model read {answer!r}, not {first.target.total!r}")
    print("The strong model read the first total correctly.", flush=True)
    results = run_all(extractor, receipts, out / "p2_strong.jsonl", show)
    broken = sum(e.failure == "error" for e in results.values())
    print(f"{len(results)} receipts read, {broken} technical failures", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--adapter", type=Path, help="repeat the pilot with a trained adapter, on clean receipts")
    parser.add_argument("--clean", action="store_true",
                        help="choose from the validation receipts with no copy in train")
    parser.add_argument("--small-only", action="store_true", help="leave the strong model for later")
    parser.add_argument("--strong-only", action="store_true", help="only collect strong outputs")
    parser.add_argument("--local-strong", metavar="MODEL", nargs="?", const=LOCAL_STRONG,
                        help="only collect strong outputs, from a model on this GPU")
    parser.add_argument("--out", type=Path, default=ROOT / "out", help="for --local-strong")
    parser.add_argument("--strong-from", type=Path, help="use outputs saved by --local-strong")
    parser.add_argument("--limit", type=int, default=RECEIPTS, help="a short trial")
    args = parser.parse_args()

    ensure_data()
    from claimgate.data import splits
    from claimgate.data.claims import generate
    from claimgate.evaluate.decisions import Decided, summarize
    from claimgate.evaluate.fields import score
    from claimgate.extract.base import ImageRef, load_extractions, run_all
    from claimgate.normalize.money import normalize_money
    from claimgate.policy.engine import decide
    from claimgate.schema import Extraction, Outcome
    from claimgate.settings import PILOT_RUNS, resolve
    from claimgate.train.train import adapter_hash

    validation = splits.load("validation")
    clean = args.clean or args.adapter is not None
    candidates = splits.load("validation", clean="train") if clean else validation
    usable = [e for e in candidates if normalize_money(e.target.total) is not None]
    chosen = random.Random(SEED).sample(usable, RECEIPTS)[: args.limit]
    gold = {e.receipt_id: e.target for e in chosen}
    receipts = [ImageRef(e.receipt_id, e.image_path, e.sha256) for e in chosen]
    stored = PILOT_RUNS / "p2_extractions.jsonl"

    def show(number: int, e: Extraction) -> None:
        print(f"  {number} {e.receipt_id} {e.failure} {e.latency_ms / 1000:.1f}s", flush=True)

    if args.local_strong:
        local_strong(args.local_strong, chosen[0], receipts, args.out, show)
        return

    strong: dict[str, Extraction] = {}
    if args.strong_from:
        # By receipt, not image hash: another machine may compress the same pixels differently.
        saved = {e.receipt_id: e for e in load_extractions(args.strong_from).values()}
        if missing := [e.receipt_id for e in chosen if e.receipt_id not in saved]:
            raise SystemExit(f"{len(missing)} receipts have no strong output: {missing[:3]}")
        strong = {e.sha256: saved[e.receipt_id] for e in chosen}
    elif not args.small_only:
        from claimgate.extract.strong import StrongExtractor

        extractor = StrongExtractor(allow_unpriced=True)
        probe = chosen[0]
        answer, _, _ = extractor.ask(
            resolve(probe.image_path),
            QUESTION,
        )
        if normalize_money(answer) != normalize_money(probe.target.total):
            raise SystemExit(f"STOP: the strong model read {answer!r}, not {probe.target.total!r}")
        print("The strong model read the first total correctly.", flush=True)
        strong = run_all(extractor, receipts, stored, show)
        if args.strong_only:
            return

    # Every kind of claim. Histories come from all of validation, claims from the chosen 50.
    claims = [
        pair for pair in generate(validation, SEED, all_kinds=True)
        if pair[0].receipt_id in gold
    ]
    photos = [
        ImageRef(c.receipt_id, c.image_path, c.image_sha256)
        for c, t in claims if t.kind == "duplicate" and "new_photo" in (t.complication or "")
    ]
    method = "small_base"
    if args.adapter:
        method = f"small_adapter:{adapter_hash(args.adapter)[:12]}"
    wanted = {i.sha256: i for i in (*receipts, *photos)}
    done = {sha for (m, sha), e in load_extractions(stored).items()
            if m == method and e.failure not in ("timeout", "error")}
    if set(wanted) <= done:  # nothing to generate, so the GPU is not needed
        kept = load_extractions(stored)
        small = {sha: kept[(method, sha)] for sha in wanted}
    else:
        from claimgate.extract.small import SmallExtractor

        limit_gpu_memory()
        small = run_all(
            SmallExtractor(method, adapter=args.adapter, image_max_pixels=IMAGE_MAX_PIXELS),
            wanted.values(), stored, show,
        )
    broken = sum(e.failure in ("timeout", "error") for e in [*small.values(), *strong.values()])

    small_wrong = {e.receipt_id: why for e in chosen
                   if (why := is_wrong(e.target, small[e.sha256].receipt))}
    strong_wrong = {e.receipt_id: why for e in chosen
                    if strong and (why := is_wrong(e.target, strong[e.sha256].receipt))}
    fixed = [r for r in small_wrong if r not in strong_wrong] if strong else []

    rows, wrong_payments = [], []
    for claim, truth in claims:
        verdict = decide(claim, small[claim.image_sha256])
        paid = verdict.authorization.amount if verdict.authorization else 0
        rows.append(Decided(
            Outcome(claim_id=claim.claim_id, receipt_id=claim.receipt_id, outcome=verdict.outcome,
                    amount_paid=paid, route=["small"], cost_usd=0, latency_ms=0,
                    flags=[f.rule_id for f in verdict.flags]),
            truth, claim.claimed_amount,
        ))
        if paid > truth.max_auto_pay:
            wrong_payments.append({"receipt_id": claim.receipt_id, "kind": truth.kind,
                                   "complication": truth.complication, "paid": paid,
                                   "allowed": truth.max_auto_pay})
    summary = summarize(rows)
    paid_by_kind = Counter(r.truth.kind for r in rows if r.outcome.outcome == "paid")

    def fields(outputs: dict[str, Extraction]) -> dict[str, object]:
        return score(gold, {e.receipt_id: outputs[e.sha256].receipt for e in chosen}).as_dict()

    share = len(fixed) / len(small_wrong) if strong and small_wrong else None
    name = "p2_adapter.json" if args.adapter else "p2_clean.json" if clean else "p2.json"
    if args.limit < RECEIPTS:
        name = "p2_trial.json"
    save(PILOT_RUNS, name, {
        "pilot": 2, "method": method,
        "strong_method": next(iter(strong.values())).method if strong else None,
        "receipts": [e.receipt_id for e in chosen],
        "provider_failures": broken, "small_wrong": small_wrong,
        "strong_wrong": strong_wrong if strong else None,
        "fixed_by_strong": fixed if strong else None, "share_fixed": share,
        "small_fields": fields(small), "strong_fields": fields(strong) if strong else None,
        "decisions": summary.model_dump(), "paid_by_kind": dict(paid_by_kind),
        "wrong_payments": wrong_payments,
    })

    print(f"\nPILOT 2 with {method}, {len(chosen)} receipts, {len(claims)} claims")
    if broken:
        print(f"  WARNING: {broken} extractions failed for technical reasons. Run again first.")
    print(f"  A. small model wrong on {len(small_wrong)}/{len(chosen)} (at least 5): "
          f"{mark(len(small_wrong) >= 5)}")
    if strong:
        text = "nothing to fix" if share is None else f"{len(fixed)}/{len(small_wrong)}"
        print(f"  B. fixed by the strong model: {text} (at least 1/3): "
              f"{mark(share is not None and share >= 1 / 3)}; strong model wrong on "
              f"{len(strong_wrong)}/{len(chosen)}")
    else:
        print(f"  B. fixed by the strong model: {mark(None)}")
    print(f"  C. wrong automatic payments {summary.wrong_payments}/{summary.automatic_payments}:")
    for kind, count in summary.claims_by_kind.items():
        print(f"     {kind}: {paid_by_kind[kind]} paid of {count}, "
              f"{summary.wrong_by_kind.get(kind, 0)} wrongly")
    if summary.wrong_payments:
        print(f"     {mark(True)}")
    else:
        print("     provisional: decide in phase 3")
    print("  This sample is too small to test the 5% limit.")
    print("  Each result has its own fallback. You decide, in docs/pilots.yaml.")


if __name__ == "__main__":
    main()
