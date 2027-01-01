"""Counts wrong payments again, by the amounts printed on the receipts.

`normalize_money` reads "165000.00" as 16,500,000. Claims, truth and readings all use it, so the
tables in results/test/policies.md can't show a payment that is 100 times too high. This script
changes no claim, reading or decision. It only divides the allowed amount by 100 on the receipts
whose labelled total is printed that way. Calibration is left out, because it is reserved for
choosing the thresholds.

It belongs to version 1. Version 2 reads these amounts correctly, so dividing again would be wrong.

    git checkout v1
    python pilots/recount_printed.py
"""

import re

from scipy.stats import beta

from claimgate import settings
from claimgate.data.claims import load_claims, load_truth
from claimgate.data.label_sets import label_sets
from claimgate.data.splits import copied_test_receipts, load
from claimgate.evaluate.decisions import Decided, is_wrong
from claimgate.extract.base import pick_method
from claimgate.normalize.money import normalize_money
from claimgate.route.replay import run_policies, saved_threshold, stored_answers
from claimgate.schema import Part

# Four or more digits, then cents, with no other separator in between.
CENTS = re.compile(r"^\D*\d{4,}[.,]00\D*$")
POLICIES = ("small_base", "small_adapter", "small_adapter_no_threshold", "strong_only", "cascade",
            "perfect_router")
COLUMNS = ("Policy", "Wrong, by the parser", "Wrong, by printed amounts", "Payments",
           "Exact 95% interval", "Valid claims paid, by printed amounts", "Wrong payments")
METHODS = ("small_base", "small_adapter", "strong")


def exact(wrong: int, paid: int) -> str:
    low = beta.ppf(0.025, wrong, paid - wrong + 1) if wrong else 0.0
    return f"{low:.1%} to {beta.ppf(0.975, wrong + 1, paid - wrong):.1%}"


def recount(part: Part, purpose: str | None) -> list[str]:
    examples = load(part, purpose, "train" if part == "validation" else None)
    everyone = {e.receipt_id for e in examples}
    groups = {"all receipts": everyone}
    if part == "test":
        groups["without receipts that have a copy elsewhere"] = everyone - copied_test_receipts()
    lines = []
    for name, labelled in label_sets(part, examples).items():
        cents = {e.receipt_id for e in labelled if CENTS.match(e.target.total or "")}
        truth = load_truth(name, settings.CLAIMS_DIR)
        pairs = [(c, truth[c.claim_id]) for c in load_claims(name, settings.CLAIMS_DIR)
                 if c.receipt_id in everyone]
        stored = stored_answers(part, name, everyone)
        full = {m: pick_method(stored, m) for m in METHODS}
        limits = {p: saved_threshold(p, full["small_base" if p == "small_base" else
                                             "small_adapter"])
                  for p in ("small_base", "small_adapter", "cascade")}
        table = run_policies(pairs, {m: stored[f] for m, f in full.items() if f}, limits,
                             lambda call: 0.0)
        for what, chosen in groups.items():
            listed = ", ".join(sorted(cents & chosen)) or "none"
            lines += ["", f"## {name}, {what}", "",
                      f"Totals printed with cents and no other separator: {listed}", "",
                      "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS)]
            for policy in POLICIES:
                before, after, paid, valid, good, found = 0, 0, 0, 0, 0, []
                for (claim, known), outcome in zip(pairs, table.rows[policy], strict=True):
                    if claim.receipt_id not in chosen:
                        continue
                    row = Decided(outcome, known, claim.claimed_amount)
                    allowed = known.max_auto_pay // (100 if claim.receipt_id in cents else 1)
                    fair = row._replace(truth=known.model_copy(update={"max_auto_pay": allowed}))
                    full_pay = (outcome.outcome == "paid"
                                and outcome.amount_paid == claim.claimed_amount)
                    paid += outcome.outcome == "paid"
                    before += is_wrong(row)
                    after += is_wrong(fair)
                    valid += known.kind == "valid"
                    good += known.kind == "valid" and full_pay and not is_wrong(fair)
                    if is_wrong(fair):
                        found.append(f"`{claim.claim_id}` ({claim.receipt_id}, {known.kind}): paid "
                                     f"{outcome.amount_paid:,}, allowed {allowed:,}")
                lines.append(f"| {policy} | {before} | {after} | {paid} | {exact(after, paid)} "
                             f"| {good} / {valid} ({good / valid:.1%}) | {'; '.join(found) or '-'} |")
    return lines


if __name__ == "__main__":
    if normalize_money("165000.00") == 165000:
        raise SystemExit("this recount is for version 1 only: git checkout v1")
    head = ["# Wrong payments by printed amounts", "",
            "Written by `pilots/recount_printed.py`. Why it exists: `docs/final_test.md`."]
    body = recount("test", "recount wrong payments by printed amounts, no model called")
    body += recount("validation", None)
    out = settings.ROOT / "results" / "test" / "printed_amounts.md"
    out.write_text("\n".join(head + body) + "\n", encoding="utf-8", newline="\n")
    print(out.read_text(encoding="utf-8"))
