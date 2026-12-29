import json
from pathlib import Path

import pytest

from claimgate.data.claims import INVALID_KINDS, generate, one_per_receipt, write_claims
from claimgate.normalize.text import tokens
from claimgate.policy.engine import decide
from claimgate.schema import Claim, ClaimTruth, Example, Extraction, LineItem, Receipt
from fakes import make_examples

Pairs = list[tuple[Claim, ClaimTruth]]
EXPECTED_RULES = {
    "amount_inflated": {"R04"}, "item_added": {"R04", "R06"}, "over_cap": {"R05"},
    "duplicate": {"R03a", "R03b"}, "excluded_item": {"R07"},
}


def gold(claim: Claim, receipt: Receipt) -> Extraction:
    return Extraction(receipt_id=claim.receipt_id, image_sha256=claim.image_sha256,
                      method="gold", raw="", receipt=receipt, failure="none")


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Example], Pairs, Path]:
    folder = tmp_path_factory.mktemp("claims")
    examples = make_examples(folder)
    claims = generate(examples, seed=0, all_kinds=True, image_dir=folder / "photos")
    return {e.receipt_id: e for e in examples}, claims, folder


def test_gold_extraction(world: tuple[dict[str, Example], Pairs, Path]) -> None:
    """The generator and the rules must agree."""
    examples, claims, _ = world
    kinds = set()
    for claim, truth in claims:
        verdict = decide(claim, gold(claim, examples[claim.receipt_id].target))
        paid = verdict.authorization.amount if verdict.authorization else 0
        fired = {f.rule_id for f in verdict.flags}
        kinds.add(truth.kind)
        if truth.kind == "valid":
            assert not verdict.flags and paid == claim.claimed_amount == truth.max_auto_pay
        else:
            assert paid <= truth.max_auto_pay
            assert fired and fired <= EXPECTED_RULES[truth.kind], (truth.kind, fired)
    assert kinds == {"valid", *INVALID_KINDS}


def test_excluded_item_is_hidden_and_only_reading_reveals_it(
    world: tuple[dict[str, Example], Pairs, Path]
) -> None:
    examples, claims, _ = world
    checked = 0
    for claim, truth in claims:
        if truth.kind != "excluded_item":
            continue
        receipt = examples[claim.receipt_id].target
        terms = set(claim.policy.excluded_terms)
        assert not any(terms & set(tokens(i.name)) for i in claim.items)
        blind = [i for i in receipt.items if not terms & set(tokens(i.name))]
        assert len(blind) < len(receipt.items)
        verdict = decide(claim, gold(claim, receipt.model_copy(update={"items": blind})))
        assert verdict.outcome == "paid"
        checked += 1
    assert checked


def test_complications_and_ids(world: tuple[dict[str, Example], Pairs, Path]) -> None:
    _, claims, _ = world
    valid = [t for _, t in claims if t.kind == "valid"]
    assert sum(t.complication is not None for t in valid) == len(valid) // 2
    invalid = [t for _, t in claims if t.kind != "valid"]
    covered = sum("cover_story" in (t.complication or "") for t in invalid)
    assert covered == len(invalid) // 2
    assert len({c.claim_id for c, _ in claims}) == len(claims)
    for claim, truth in claims:
        assert f'"{truth.kind}"' not in claim.model_dump_json()
        assert len(claim.history) == (6 if truth.kind == "duplicate" else 5)


def test_default_mode_is_repeatable(tmp_path: Path) -> None:
    examples = make_examples(tmp_path)
    runs = []
    for _ in range(2):
        claims = generate(examples, seed=3, image_dir=tmp_path / "photos")
        write_claims(claims, tmp_path / "out", "validation")
        runs.append((tmp_path / "out/validation.jsonl").read_bytes())
    assert runs[0] == runs[1]
    assert len(claims) == 60  # one valid and one invalid each
    first = json.loads(runs[0].splitlines()[0])
    assert "kind" not in first and "max_auto_pay" not in first
    picked = one_per_receipt(claims, seed=0)
    assert len(picked) == 30 and 5 < sum(t.kind == "valid" for _, t in picked) < 25


def test_unreadable_receipts_get_no_claim(tmp_path: Path) -> None:
    examples = make_examples(tmp_path)
    examples[0].target.total = None
    examples[1].target.items[0].price = "abc"
    used = {c.receipt_id for c, _ in generate(examples, seed=0, image_dir=tmp_path / "p")}
    assert used == {e.receipt_id for e in examples[2:]}


def test_parts_are_not_mixed(tmp_path: Path) -> None:
    mixed = make_examples(tmp_path, 10) + make_examples(tmp_path, 10, part="calibration")
    with pytest.raises(ValueError):
        generate(mixed, seed=0)


def test_a_discount_line_is_never_the_forbidden_item(tmp_path: Path) -> None:
    examples = make_examples(tmp_path)
    changed = []
    for e in examples:
        items = [*e.target.items, LineItem(name="Discount BCA", price="-1.000")]
        changed.append(e.model_copy(update={"target": e.target.model_copy(update={"items": items})}))
    claims = [c for c, t in generate(changed, seed=0, all_kinds=True, image_dir=tmp_path / "new")
              if t.kind == "excluded_item"]
    assert claims
    for claim in claims:
        assert any(i.price < 0 for i in claim.items)  # the discount stays on the claim
