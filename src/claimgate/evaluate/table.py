"""One table comparing the stored extraction methods on the same receipts."""

from collections.abc import Hashable, Iterable, Sequence

from claimgate.evaluate.bootstrap import Array, by_receipt, f1, interval
from claimgate.evaluate.fields import score
from claimgate.schema import Example, Extraction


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
    unfinished = []
    for name, rows in sorted(methods.items()):
        broken = sum(r.failure in ("timeout", "error") for r in rows.values())
        if len(rows) < len(gold) or broken:
            unfinished.append(f"{name}: {len(rows) - broken} of {len(gold)}")
            continue

        def counts(receipt_id: str, rows: dict[str, Extraction] = rows) -> tuple[int, int, int]:
            c = score({receipt_id: gold[receipt_id]}, {receipt_id: rows[receipt_id].receipt}).micro
            return c.tp, c.fp, c.fn

        sums: dict[Hashable, Array] = by_receipt(gold, lambda i: i, counts)
        spread = interval(sums, f1)
        s = score(gold, {i: r.receipt for i, r in rows.items()})
        seconds = sorted(r.latency_ms / 1000 for r in rows.values())[len(rows) // 2]
        lines.append(
            f"| {name} | {spread.point:.3f} ({spread.low:.3f} to {spread.high:.3f}) | "
            f"{s.exact_total:.0%} | {s.exact_items:.0%} | {s.valid_outputs:.0%} | {seconds:.1f} |"
        )
    if unfinished:
        lines += ["", "Not compared, because receipts are missing: " + "; ".join(unfinished)]
    return "\n".join(lines)
