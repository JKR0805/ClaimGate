"""Measures the CORD labels. Reads official training and validation receipts, never test."""

import statistics
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

from claimgate import settings
from claimgate.data import splits
from claimgate.data.claims import readable
from claimgate.data.dedup import contents, near_pairs
from claimgate.evaluate.fields import AMOUNT_FIELDS
from claimgate.normalize.money import normalize_money
from claimgate.route.checks import arithmetic
from claimgate.schema import Example, Model


class LabelAudit(Model):
    receipts: int
    readable_total: int
    can_carry_claim: int
    one_item: int
    median_total: int
    upper_quartile_total: int
    largest_total: int
    checkable_sums: int
    adding_up: int
    same_contents: int
    near_photos: int
    present: dict[str, int]
    failing_sums: list[str]


def measure(examples: Sequence[Example]) -> LabelAudit:
    totals = sorted(t for e in examples if (t := normalize_money(e.target.total)) is not None)
    sums = {e.receipt_id: arithmetic(e.target) for e in examples}
    seen = Counter(c for e in examples if (c := contents(e.target)) is not None)
    near = {i for pair in near_pairs(examples) for i in pair}
    return LabelAudit(
        receipts=len(examples),
        readable_total=len(totals),
        can_carry_claim=sum(readable(e) is not None for e in examples),
        one_item=sum(len(e.target.items) == 1 for e in examples),
        median_total=round(statistics.median(totals)),
        upper_quartile_total=round(statistics.quantiles(totals, n=4, method="inclusive")[2]),
        largest_total=totals[-1],
        checkable_sums=sum(s != "unknown" for s in sums.values()),
        adding_up=sum(s == "pass" for s in sums.values()),
        same_contents=sum(n for n in seen.values() if n > 1),
        near_photos=len(near),
        present={f: sum(normalize_money(getattr(e.target, f)) is not None for e in examples)
                 for f in AMOUNT_FIELDS},
        failing_sums=[i for i, s in sums.items() if s == "fail"],
    )


def render(audits: dict[str, LabelAudit]) -> str:
    rows = [
        ("Receipts", "receipts"), ("Readable total", "readable_total"),
        ("Can carry a claim", "can_carry_claim"), ("One item only", "one_item"),
        ("Median total (Rp)", "median_total"),
        ("75th percentile total (Rp)", "upper_quartile_total"),
        ("Largest total (Rp)", "largest_total"),
        ("Total and all item prices readable", "checkable_sums"),
        ("Of those, adding up within 1%", "adding_up"),
        ("Same total and items as another receipt in the part", "same_contents"),
        ("Near-duplicate photo in the part", "near_photos"),
    ]
    names = list(audits)
    lines = [
        "# Label audit", "",
        "Written by `claimgate data audit`. Test labels are not read.", "",
        "| | " + " | ".join(names) + " |", "|---|" + "---|" * len(names),
        *(f"| {title} | " + " | ".join(f"{getattr(audits[n], key):,}" for n in names) + " |"
          for title, key in rows),
        "", "## Receipts showing each amount", "",
        "| Field | " + " | ".join(names) + " |", "|---|" + "---|" * len(names),
        *(f"| {f} | " + " | ".join(str(audits[n].present[f]) for n in names) + " |"
          for f in AMOUNT_FIELDS),
        "", "## Receipts whose labels don't add up", "",
        "A failed check doesn't mean the label is wrong. It sends a receipt to the strong model.", "",
        *(f"- {n}: {', '.join(audits[n].failing_sums) or 'none'}" for n in names), "",
    ]
    return "\n".join(lines)


def write_audit(path: Path | None = None) -> Path:
    target = path or settings.ROOT / "docs" / "audit.md"
    training = [*splits.load("train"), *splits.load("calibration")]
    training.sort(key=lambda e: e.receipt_id)
    audits = {"training (800)": measure(training), "validation (100)":
              measure(splits.load("validation"))}
    target.write_text(render(audits), encoding="utf-8", newline="\n")
    return target
