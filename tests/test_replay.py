import math
import random

import pytest

from claimgate.evaluate.decisions import Decided, is_correct, is_wrong
from claimgate.route.calibrate import Pairs
from claimgate.route.replay import MIX, Threshold, l4_cost, render, run_policies
from claimgate.schema import ClaimTruth, Extraction, Outcome
from fakes import make_claim, make_extraction, make_past, make_receipt
from test_cascade import sure

LIMITS: dict[str, Threshold | str] = {
    "small_base": Threshold(0.5), "small_adapter": Threshold(0.5), "cascade": Threshold(0.5),
}
PRICES = {"small": 1.0, "strong": 10.0, "ocr": 0.0}


def cost(call: Extraction) -> float:
    return PRICES[call.method]


def make_world(seed: int, n: int = 60) -> tuple[Pairs, dict[str, dict[str, Extraction]]]:
    """Claims of every kind, and models that are sometimes unsure, wrong or broken."""
    rng = random.Random(seed)
    pairs, methods = [], {m: {} for m in ("ocr_rules", "small_base", "small_adapter", "strong")}
    for i in range(n):
        name, kind = f"r{i:02d}", rng.choice(["valid", "amount_inflated", "duplicate"])
        claim = make_claim(
            claim_id=f"C{i}", receipt_id=name, image_path=f"{name}.png",
            claimed_amount=45_000 if kind == "amount_inflated" else 40_000,
            history=[make_past(image_sha256="new" if kind == "duplicate" else "old")],
        )
        allowed = 0 if kind == "duplicate" else 40_000
        pairs.append((claim, ClaimTruth(claim_id=claim.claim_id, kind=kind, complication=None,
                                        max_auto_pay=allowed)))
        for method, stored in methods.items():
            broken = rng.random() < 0.15
            misread = make_receipt(total=rng.choice(["45.000", "30.000"]))
            found = sure(misread if rng.random() < 0.3 else None, rng.random())
            found = make_extraction(failure="invalid_json") if broken else found
            tier = {"ocr_rules": "ocr", "strong": "strong"}.get(method, "small")
            stored[name] = found.model_copy(update={"method": tier, "receipt_id": name})
    return pairs, methods


def correct(pairs: Pairs, rows: list[Outcome]) -> list[bool]:
    return [is_correct(Decided(o, t, c.claimed_amount))
            for o, (c, t) in zip(rows, pairs, strict=True)]


@pytest.mark.parametrize("seed", range(5))
def test_policies_on_random_worlds(seed: int) -> None:
    pairs, methods = make_world(seed)
    table = run_policies(pairs, methods, LIMITS, cost)
    assert not table.skipped and len(table.rows) == 8 + len(MIX)

    small, strong = table.rows["small_adapter_no_threshold"], table.rows["strong_only"]
    assert table.rows["random_mix_0.0"] == small and table.rows["random_mix_1.0"] == strong
    # A claim that goes to the strong model at one share also does at every larger one.
    before = 0
    for share in MIX:
        now = sum(o.route == ["strong"] for o in table.rows[f"random_mix_{share:.1f}"])
        assert now >= before
        before = now

    for row in table.rows["cascade"]:  # an escalated claim pays for both calls
        assert row.cost_usd == (1.0 if row.route == ["small"] else 11.0)
    assert {o.cost_usd for o in table.rows["small_adapter"]} == {1.0}
    assert {o.outcome for o in table.rows["all_review"]} == {"review"}

    best = correct(pairs, table.rows["perfect_router"])
    for name in ("cascade", "small_adapter", "small_adapter_no_threshold", "strong_only",
                 *(f"random_mix_{s:.1f}" for s in MIX)):
        reached = correct(pairs, table.rows[name])
        assert all(b or not r for b, r in zip(best, reached, strict=True)), name
    for row, (claim, truth) in zip(table.rows["perfect_router"], pairs, strict=True):
        assert not is_wrong(Decided(row, truth, claim.claimed_amount))


def test_perfect_router_takes_the_cheaper_model() -> None:
    pairs, methods = make_world(0)
    table = run_policies(pairs, methods, LIMITS, cost)
    small = correct(pairs, table.rows["small_adapter_no_threshold"])
    for row, ok in zip(table.rows["perfect_router"], small, strict=True):
        assert (row.route == ["small"]) == ok


def test_no_threshold_skips_the_checks() -> None:
    claim = make_claim(claimed_amount=40_000, image_path="r.png")
    truth = ClaimTruth(claim_id="CLM-1", kind="valid", complication=None, max_auto_pay=40_000)
    odd = sure(make_receipt(total="55.000"), 0.9).model_copy(update={"method": "small"})
    table = run_policies([(claim, truth)], {"small_adapter": {"r": odd}}, LIMITS, cost)
    assert table.rows["small_adapter_no_threshold"][0].outcome == "paid"
    assert table.rows["small_adapter"][0].outcome == "review"


def test_missing_answers_are_named_and_not_counted_as_review() -> None:
    pairs, methods = make_world(1)
    del methods["strong"]["r00"]
    del methods["ocr_rules"]
    limits: dict[str, Threshold | str] = {**LIMITS, "small_base": "not calibrated yet"}
    table = run_policies(pairs, methods, limits, cost)
    assert "1 images, such as r00" in table.skipped["cascade"]
    assert {"strong_only", "perfect_router", "random_mix_0.5", "ocr_rules"} <= set(table.skipped)
    assert table.skipped["small_base"] == "not calibrated yet"
    assert set(table.rows) == {"all_review", "small_adapter", "small_adapter_no_threshold"}
    assert "not calibrated yet" in render(pairs, table)


def test_render() -> None:
    pairs, methods = make_world(2)
    text = render(pairs, run_policies(pairs, methods, LIMITS, cost))
    assert "| perfect_router |" in text and "both models agreed" in text
    assert "not measured" not in text
    unknown = render(pairs, run_policies(pairs, methods, LIMITS, lambda _: math.nan))
    assert "not measured" in unknown


def test_agreement_payments_are_counted() -> None:
    claim = make_claim(claimed_amount=50_000, image_path="r.png")
    truth = ClaimTruth(claim_id="CLM-1", kind="amount_inflated", complication=None,
                       max_auto_pay=40_000)
    honest = (make_claim(claim_id="CLM-2", image_path="s.png"),
              ClaimTruth(claim_id="CLM-2", kind="valid", complication=None, max_auto_pay=40_000))
    shared = make_extraction(make_receipt(total="55.000"))  # both models misread the total
    unread = make_extraction(failure="invalid_json")
    methods = {
        method: {"r": shared.model_copy(update={"method": tier}),
                 "s": unread.model_copy(update={"method": tier})}
        for method, tier in (("small_adapter", "small"), ("strong", "strong"))
    }
    pairs = [(claim, truth), honest]
    text = render(pairs, run_policies(pairs, methods, LIMITS, cost))
    assert "both models agreed: 1, of which wrong: 1." in text


def test_l4_cost() -> None:
    def call(method: str) -> Extraction:
        return make_extraction().model_copy(update={"method": method, "latency_ms": 3_600_000})

    price = l4_cost({"small_adapter": 1800})
    assert price(call("strong:Qwen")) == pytest.approx(0.273)
    assert price(call("small_adapter:abc")) == pytest.approx(0.273 / 2)  # not the laptop's time
    assert math.isnan(price(call("small_base"))) and price(call("ocr_rules")) == 0
