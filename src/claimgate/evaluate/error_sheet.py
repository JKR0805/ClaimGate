"""A sheet of failures to read by hand, with an empty column for the cause."""

import csv
import random
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from claimgate.evaluate.decisions import Decided, is_wrong
from claimgate.evaluate.fields import AMOUNT_FIELDS, item_bag
from claimgate.normalize.money import normalize_money
from claimgate.schema import Receipt

OTHER_FAILURES = 30


class FieldError(NamedTuple):
    receipt_id: str
    field: str
    gold: str
    predicted: str
    cause: str = ""


class DecisionError(NamedTuple):
    claim_id: str
    receipt_id: str
    problem: str
    kind: str
    complication: str
    claimed: int
    paid: int
    allowed: int
    flags: str
    cause: str = ""


def _items(bag: Mapping[tuple[str, int | None], int]) -> str:
    return "; ".join(f"{name} = {price}" + (f" x{n}" if n > 1 else "")
                     for (name, price), n in bag.items())


def field_errors(
    golds: Mapping[str, Receipt], predictions: Mapping[str, Receipt | None]
) -> list[FieldError]:
    """Every field that `evaluate.fields` counts as an error."""
    errors = []
    for receipt_id, gold in golds.items():
        shown = predictions.get(receipt_id)
        if shown is None:
            errors.append(FieldError(receipt_id, "output", "", "no valid output"))
            shown = Receipt()
        for name in AMOUNT_FIELDS:
            wanted, got = getattr(gold, name), getattr(shown, name)
            if normalize_money(wanted) != normalize_money(got):
                errors.append(FieldError(receipt_id, name, wanted or "", got or ""))
        missing = item_bag(gold) - item_bag(shown)
        extra = item_bag(shown) - item_bag(gold)
        if missing or extra:
            errors.append(FieldError(receipt_id, "items", _items(missing), _items(extra)))
    return errors


def _problem(d: Decided) -> str | None:
    """Wrong payments first, then valid claims that were not paid in full."""
    if is_wrong(d):
        return "wrong payment"
    if d.truth.kind != "valid":
        return None
    if d.outcome.outcome != "paid":
        return f"valid claim: {d.outcome.outcome}"
    return "valid claim: underpaid" if d.outcome.amount_paid < d.claimed_amount else None


def decision_errors(
    rows: Sequence[Decided], others: int = OTHER_FAILURES, seed: int = 0
) -> list[DecisionError]:
    """Every wrong payment, and a random sample of the other failures."""
    wrong: list[DecisionError] = []
    rest: list[DecisionError] = []
    for d in rows:
        problem = _problem(d)
        if problem is None:
            continue
        error = DecisionError(
            d.outcome.claim_id, d.outcome.receipt_id, problem, d.truth.kind,
            d.truth.complication or "", d.claimed_amount, d.outcome.amount_paid,
            d.truth.max_auto_pay, " ".join(d.outcome.flags),
        )
        (wrong if is_wrong(d) else rest).append(error)
    sample = random.Random(seed).sample(rest, min(others, len(rest)))
    return [*wrong, *sample]


def write_sheet(errors: Sequence[FieldError] | Sequence[DecisionError], path: Path) -> None:
    """CSV with a byte-order mark, so a spreadsheet program reads it correctly."""
    if not errors:
        raise ValueError("there are no failures to write")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(errors[0]._fields)
        # A leading apostrophe stops a spreadsheet from running receipt text as a formula.
        writer.writerows(
            [f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v for v in e]
            for e in errors
        )
