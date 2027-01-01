"""Runs every policy on stored extractions, without calling a model.

Only the scoring and the perfect router look at the truth.
"""

import hashlib
import json
import math
import random
from collections.abc import Callable, Hashable, Mapping, Sequence
from typing import NamedTuple

from claimgate import settings
from claimgate.data.claims import load_claims, load_truth
from claimgate.data.label_sets import label_sets
from claimgate.data.splits import copied_test_receipts, load
from claimgate.evaluate.bootstrap import Array, by_receipt, interval, paired
from claimgate.evaluate.decisions import Decided, is_correct, is_wrong, reweight, summarize
from claimgate.extract.base import answers_by_name, pick_method
from claimgate.extract.strong import gpu_cost, price_entry
from claimgate.route.calibrate import (
    Pairs,
    Stored,
    image_name,
    load_calibration,
    require_all,
)
from claimgate.route.cascade import finish, is_valid, route
from claimgate.route.confidence import Kind
from claimgate.schema import Claim, Extraction, Outcome, Part

MIX = [i / 10 for i in range(11)]
COLUMNS = (
    "Policy", "Automation", "Wrong / automatic payments", "Wrong-payment rate (95% interval)",
    "Overpaid share", "Valid claims completed", "Valid claims rejected", "USD per 1,000 claims",
)
# What the differences in valid claims paid are shown for.
COMPARED = (("cascade", "small_adapter"), ("cascade", "small_adapter_no_threshold"),
            ("small_adapter", "small_base"))
VIOLATION_RATES = (0.01, 0.05, 0.10, 0.50)
Cost = Callable[[Extraction], float]  # USD of one call; NaN when it was not measured


class Threshold(NamedTuple):
    value: float
    kind: Kind = "min"


def _row(
    claim: Claim, accepted: Extraction | None, path: Sequence[str], calls: Sequence[Extraction],
    cost: Cost,
) -> Outcome:
    return finish(claim, accepted, path, sum(map(cost, calls)), sum(e.latency_ms for e in calls))


def all_review(claims: Sequence[Claim]) -> list[Outcome]:
    return [finish(c, None, ["review"]) for c in claims]


def single(claims: Sequence[Claim], stored: Stored, name: str, cost: Cost) -> list[Outcome]:
    """One model without a threshold or checks. Only invalid outputs skip the engine."""
    rows = []
    for claim in claims:
        found = stored[image_name(claim)]
        rows.append(_row(claim, found if is_valid(found) else None, [name], [found], cost))
    return rows


def tiered(
    claims: Sequence[Claim], small: Stored, strong: Stored | None, limit: Threshold, cost: Cost
) -> list[Outcome]:
    """The cascade, or only its small tier if there is no strong model."""
    rows = []
    for claim in claims:
        name = image_name(claim)
        found = route(
            small[name], None if strong is None else lambda n=name: strong[n],  # type: ignore[misc]
            limit.value, limit.kind,
        )
        rows.append(_row(claim, found.accepted, [found.reason], found.calls, cost))
    return rows


def random_mix(
    small: Sequence[Outcome], strong: Sequence[Outcome], share: float, seed: int = 0
) -> list[Outcome]:
    """Each claim goes to the strong model with probability `share`.

    A claim keeps its random number for every share, so the mixes differ only by the share.
    """
    rng = random.Random(seed)
    draws = [rng.random() for _ in small]
    return [b if u < share else a for a, b, u in zip(small, strong, draws, strict=True)]


def perfect_router(
    pairs: Pairs, small: Sequence[Outcome], strong: Sequence[Outcome]
) -> list[Outcome]:
    """The cheaper model whose automatic result is correct, else a person. An upper bound."""
    rows = []
    for (claim, truth), *options in zip(pairs, small, strong, strict=True):
        right = [o for o in options if is_correct(Decided(o, truth, claim.claimed_amount))]
        rows.append(right[0] if right else finish(claim, None, ["review"]))
    return rows


class Table(NamedTuple):
    rows: dict[str, list[Outcome]]
    skipped: dict[str, str]  # policy: why it is missing


def run_policies(
    pairs: Pairs,
    methods: Mapping[str, Stored],
    thresholds: Mapping[str, Threshold | str],
    cost: Cost,
) -> Table:
    """`methods` holds ocr_rules, small_base, small_adapter and strong, where available.

    `thresholds` holds small_base, small_adapter and cascade: a threshold, or why there is none.
    """
    claims = [c for c, _ in pairs]
    ready: dict[str, Stored] = {}
    why: dict[str, str] = {}
    for method in ("ocr_rules", "small_base", "small_adapter", "strong"):
        try:
            require_all(pairs, methods.get(method, {}), method)
            ready[method] = methods[method]
        except Exception as error:  # noqa: BLE001 - reported in the table
            why[method] = str(error)

    rows, skipped = {"all_review": all_review(claims)}, {}

    def add(name: str, needs: Sequence[str], make: Callable[[], list[Outcome]]) -> None:
        missing = [why[m] for m in needs if m in why]
        limit = thresholds.get(name, "")
        if missing:
            skipped[name] = "; ".join(missing)
        elif isinstance(limit, str) and name in ("small_base", "small_adapter", "cascade"):
            skipped[name] = limit or "not calibrated yet"
        else:
            rows[name] = make()

    def limit(name: str) -> Threshold:
        found = thresholds[name]
        assert isinstance(found, Threshold)
        return found

    both = ("small_adapter", "strong")
    add("ocr_rules", ["ocr_rules"],
        lambda: single(claims, ready["ocr_rules"], "ocr_rules", cost))
    for name in ("small_base", "small_adapter"):
        add(name, [name], lambda n=name: tiered(  # type: ignore[misc]
            claims, ready[n], None, limit(n), cost))
    add("small_adapter_no_threshold", ["small_adapter"],
        lambda: single(claims, ready["small_adapter"], "small", cost))
    add("strong_only", ["strong"], lambda: single(claims, ready["strong"], "strong", cost))
    for share in MIX:
        add(f"random_mix_{share:.1f}", both, lambda p=share: random_mix(  # type: ignore[misc]
            rows["small_adapter_no_threshold"], rows["strong_only"], p))
    add("cascade", both, lambda: tiered(
        claims, ready["small_adapter"], ready["strong"], limit("cascade"), cost))
    add("perfect_router", both, lambda: perfect_router(
        pairs, rows["small_adapter_no_threshold"], rows["strong_only"]))
    return Table(rows, skipped)


def _share(value: float | None) -> str:
    return "-" if value is None else f"{value:.1%}"


def _by_kind(decided: Mapping[str, Sequence[Decided]]) -> list[str]:
    totals = summarize(decided["all_review"]).claims_by_kind
    kinds = sorted(totals)
    lines = ["", "## Wrong payments by kind of claim", "",
             "| Policy | " + " | ".join(f"{k} (of {totals[k]})" for k in kinds) + " |",
             "|---|" + "---|" * len(kinds)]
    for name, rows in decided.items():
        wrong = summarize(rows).wrong_by_kind
        lines.append(f"| {name} | " + " | ".join(str(wrong.get(k, 0)) for k in kinds) + " |")
    return lines


def _differences(decided: Mapping[str, Sequence[Decided]]) -> list[str]:
    """Valid claims paid in full, on the same resampled receipts."""
    def sums(name: str) -> dict[Hashable, Array]:
        return by_receipt(
            decided[name], lambda d: d.outcome.receipt_id,
            lambda d: (d.truth.kind == "valid" and is_correct(d), d.truth.kind == "valid"))

    lines = []
    for first, second in COMPARED:
        if first in decided and second in decided:
            gap = paired(sums(first), sums(second))
            lines.append(f"| {first} minus {second} | {gap.point:+.1%} "
                         f"({gap.low:+.1%} to {gap.high:+.1%}) |")
    if not lines:
        return []
    return ["", "## Difference in valid claims completed", "",
            "| Policies | Difference (95% interval) |", "|---|---|", *lines]


def render(pairs: Pairs, table: Table) -> str:
    """Markdown. Automation always stands next to the wrong payments and the perfect router."""
    receipts = len({c.receipt_id for c, _ in pairs})
    lines = [
        f"{len(pairs)} claims from {receipts} receipts", "",
        "| " + " | ".join(COLUMNS) + " |", "|" + "---|" * len(COLUMNS),
    ]
    decided = {
        name: [Decided(o, t, c.claimed_amount) for o, (c, t) in zip(rows, pairs, strict=True)]
        for name, rows in table.rows.items()
    }
    for name, rows in decided.items():
        s = summarize(rows)
        sums: dict[Hashable, Array] = by_receipt(
            rows, lambda d: d.outcome.receipt_id,
            lambda d: (is_wrong(d), d.outcome.outcome == "paid"),
        )
        spread = interval(sums)
        rate = "-" if s.wrong_pay_rate is None else (
            f"{s.wrong_pay_rate:.1%} ({spread.low:.1%} to {spread.high:.1%})")
        if s.automatic_payments and not s.wrong_payments:
            # Resampling can't show how uncertain zero is.
            rate = f"0.0% (exact: 0.0% to {1 - 0.025 ** (1 / s.automatic_payments):.1%})"
        cost = s.cost_per_1k
        price = "not measured" if cost is None or math.isnan(cost) else f"{cost:.3f}"
        lines.append(
            f"| {name} | {_share(s.automation)} | {s.wrong_payments} / {s.automatic_payments} "
            f"| {rate} | {_share(s.overpaid_share)} | {_share(s.valid_completed)} "
            f"| {_share(s.valid_rejected)} | {price} |"
        )
    if "cascade" in decided:
        agreed = [d for d in decided["cascade"] if d.outcome.route == ["strong_agreement"]]
        paid = sum(d.outcome.outcome == "paid" for d in agreed)
        wrong = sum(map(is_wrong, agreed))
        lines += ["", f"Cascade payments accepted because both models agreed: {paid}, "
                  + f"of which wrong: {wrong}."]
    lines += _by_kind(decided) + _differences(decided)
    lines += [
        "", "## If invalid claims were rarer", "",
        "Automation, then the wrong-payment rate, for assumed shares of invalid claims.", "",
        "| Policy | " + " | ".join(f"{r:.0%}" for r in VIOLATION_RATES) + " |",
        "|---|" + "---|" * len(VIOLATION_RATES),
    ]
    for name, rows in decided.items():
        cells = [reweight(rows, r) for r in VIOLATION_RATES]
        shown = [f"{_share(s.automation)}, {_share(s.wrong_pay_rate)}" for s in cells]
        lines.append(f"| {name} | " + " | ".join(shown) + " |")
    if table.skipped:
        lines += ["", "## Not compared", ""]
        groups: dict[str, list[str]] = {}
        for name, reason in table.skipped.items():
            groups.setdefault(reason, []).append(name)
        lines += [f"- {', '.join(names)}: {reason}" for reason, names in groups.items()]
    return "\n".join(lines) + "\n"


def l4_cost(l4_seconds: Mapping[str, float]) -> Cost:
    """Seconds on the L4 x its price.

    The strong model only runs there, so its stored times are used. The small one also runs on
    the laptop, so it needs its measured seconds per receipt.
    """
    prices = {
        "strong": price_entry(settings.STRONG_MODEL, allow_unpriced=False),
        "small": price_entry(settings.SMALL_MODEL, allow_unpriced=False),
    }

    def cost(call: Extraction) -> float:
        if call.method.startswith("strong:"):
            return gpu_cost(call.latency_ms, prices["strong"])
        if call.method.startswith("small_"):
            seconds = l4_seconds.get(call.method.split(":")[0], math.nan)
            return gpu_cost(seconds * 1000, prices["small"])
        return 0.0  # OCR runs on a CPU

    return cost


def saved_threshold(policy: str, small_method: str | None) -> Threshold | str:
    saved = load_calibration(policy)
    if saved is None:
        return "not calibrated yet"
    if saved["chosen"] is None:
        return "no threshold met any of the limits"
    if saved["small_method"] != small_method:
        return "calibrated with another adapter"
    return Threshold(saved["chosen"]["threshold"], saved["kind"])


class ReleaseRow(NamedTuple):
    """How one bundle handled one claim, without the truth itself."""

    claim_id: str
    receipt_id: str
    category: str
    metrics: dict[str, float]


def release_rows(
    small_method: str, with_strong: bool, threshold: float, kind: Kind
) -> tuple[list[ReleaseRow], str]:
    """The claims of the clean validation receipts, and a hash of those claims.

    A missing answer stops the check, because it would look like a claim sent to a person.
    """
    receipts = {e.receipt_id for e in load("validation", clean="train")}
    truth = load_truth("validation", settings.CLAIMS_DIR)
    pairs = [(c, truth[c.claim_id]) for c in load_claims("validation", settings.CLAIMS_DIR)
             if c.receipt_id in receipts]
    stored = answers_by_name([settings.EXTRACTIONS_DIR / "validation.jsonl"])
    small = stored.get(small_method, {})
    require_all(pairs, small, small_method)
    strong = None
    if with_strong:
        strong = stored.get(f"strong:{settings.STRONG_MODEL}", {})
        require_all(pairs, strong, "the strong model")
    outcomes = tiered([c for c, _ in pairs], small, strong, Threshold(threshold, kind),
                      lambda call: 0.0)
    rows = []
    for (claim, known), outcome in zip(pairs, outcomes, strict=True):
        decided = Decided(outcome, known, claim.claimed_amount)
        rows.append(ReleaseRow(
            claim.claim_id, claim.receipt_id, "valid" if known.kind == "valid" else "invalid",
            {"wrong_payment": float(is_wrong(decided)), "correct": float(is_correct(decided)),
             "automatic_payment": float(outcome.outcome == "paid")},
        ))
    body = "\n".join(c.model_dump_json() + t.model_dump_json() for c, t in pairs)
    return rows, hashlib.sha256(body.encode()).hexdigest()


def replay_part(part: Part, purpose: str | None = None) -> str:
    """The table for the stored claims and extractions of one part."""
    if part not in ("validation", "test"):
        raise ValueError("policies are compared on validation or test claims only")
    examples = load(part, purpose, "train" if part == "validation" else None)
    sets = list(label_sets(part, examples))
    receipts = {e.receipt_id for e in examples}
    if part != "test" and len(sets) == 1:
        return _replay_set(part, part, receipts)
    clean = receipts - copied_test_receipts()
    return "\n".join(
        f"# {name}, {what}\n\n{_replay_set(part, name, chosen)}"
        for name in sets
        for what, chosen in (("all receipts", receipts),
                             ("without receipts that have a copy elsewhere", clean)))


def stored_answers(part: str, name: str, receipts: set[str]) -> dict[str, dict[str, Extraction]]:
    """Both label sets share the answers on receipts. New photos are only looked up in their own
    set's file, because the same claim ID can stand for another photo."""
    found = answers_by_name([settings.EXTRACTIONS_DIR / f"{part}.jsonl"])
    if name == part:
        return found
    own = answers_by_name([settings.EXTRACTIONS_DIR / f"{name}.jsonl"])
    return {method: {n: e for n, e in rows.items() if n in receipts} | own.get(method, {})
            for method, rows in found.items()}


def _replay_set(part: Part, name: str, receipts: set[str]) -> str:
    truth = load_truth(name, settings.CLAIMS_DIR)
    pairs = [(c, truth[c.claim_id]) for c in load_claims(name, settings.CLAIMS_DIR)
             if c.receipt_id in receipts]
    stored = stored_answers(part, name, receipts)
    full = {n: pick_method(stored, n) for n in ("ocr_rules", "small_base", "small_adapter", "strong")}
    thresholds = {
        "small_base": saved_threshold("small_base", full["small_base"]),
        "small_adapter": saved_threshold("small_adapter", full["small_adapter"]),
        "cascade": saved_threshold("cascade", full["small_adapter"]),
    }
    timings = settings.L4_SECONDS_PATH
    seconds = json.loads(timings.read_text(encoding="utf-8")) if timings.is_file() else {}
    table = run_policies(
        pairs, {n: stored[m] for n, m in full.items() if m}, thresholds, l4_cost(seconds)
    )
    return render(pairs, table)
