"""One table comparing the stored extraction methods on the same receipts."""

from collections.abc import Hashable, Iterable, Sequence

from claimgate import settings
from claimgate.data.label_sets import label_sets
from claimgate.data.splits import copied_test_receipts, load
from claimgate.evaluate.bootstrap import Array, by_receipt, f1, interval, paired
from claimgate.evaluate.fields import score
from claimgate.extract.base import load_extractions
from claimgate.schema import Example, Extraction, Part


def method_table(examples: Sequence[Example], stored: Iterable[Extraction]) -> str:
    """Only methods that have read every receipt are compared."""
    gold = {e.receipt_id: e.target for e in examples}
    methods: dict[str, dict[str, Extraction]] = {}
    for row in stored:
        if row.receipt_id in gold:
            methods.setdefault(row.method, {})[row.receipt_id] = row
    lines = [
        f"{len(gold)} receipts", "",
        "| Method | Micro F1 (95% interval) | Exact total | Exact items | Valid | s/receipt |",
        "|---|---|---|---|---|---|",
    ]
    unfinished, measured = [], {}
    for name, rows in sorted(methods.items()):
        broken = sum(r.failure in ("timeout", "error") for r in rows.values())
        if len(rows) < len(gold) or broken:
            unfinished.append(f"{name}: {len(rows) - broken} of {len(gold)}")
            continue

        def counts(receipt_id: str, rows: dict[str, Extraction] = rows) -> tuple[int, int, int]:
            c = score({receipt_id: gold[receipt_id]}, {receipt_id: rows[receipt_id].receipt}).micro
            return c.tp, c.fp, c.fn

        sums: dict[Hashable, Array] = by_receipt(gold, lambda i: i, counts)
        measured[name] = sums
        spread = interval(sums, f1)
        s = score(gold, {i: r.receipt for i, r in rows.items()})
        seconds = sorted(r.latency_ms / 1000 for r in rows.values())[len(rows) // 2]
        lines.append(
            f"| {name} | {spread.point:.3f} ({spread.low:.3f} to {spread.high:.3f}) | "
            f"{s.exact_total:.0%} | {s.exact_items:.0%} | {s.valid_outputs:.0%} | {seconds:.1f} |"
        )
    trained = next((n for n in measured if n.startswith("small_adapter:")), None)
    if trained and len(measured) > 1:
        lines += ["", "F1 of the trained small model minus another method's:", "", "| Minus | Difference (95% interval) |", "|---|---|"]
        for name in sorted(set(measured) - {trained}):
            gap = paired(measured[trained], measured[name], f1)
            lines.append(f"| {name} | {gap.point:+.3f} ({gap.low:+.3f} to {gap.high:+.3f}) |")
    if unfinished:
        lines += ["", "Not compared, because receipts are missing: " + "; ".join(unfinished)]
    return "\n".join(lines)


def score_part(part: Part, purpose: str | None = None) -> str:
    """The stored methods of one part. Test is shown with both label sets, and without copies."""
    examples = load(part, purpose, clean="train" if part == "validation" else None)
    stored = list(load_extractions(settings.EXTRACTIONS_DIR / f"{part}.jsonl").values())
    sets = label_sets(part, examples)
    if part != "test" and len(sets) == 1:
        return method_table(examples, stored)
    copied = copied_test_receipts()
    sections = []
    for name, labelled in sets.items():
        sections += [f"# {name}, all receipts", "", method_table(labelled, stored), "",
                     f"# {name}, without receipts that have a copy elsewhere", "",
                     method_table([e for e in labelled if e.receipt_id not in copied], stored), ""]
    return "\n".join(sections)
