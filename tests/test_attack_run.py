from collections import Counter
from pathlib import Path
from typing import Any

import pytest
import yaml

from claimgate import settings
from claimgate.attacks.cases import (
    ATTACKER,
    CHANNELS,
    MARKER,
    Attack,
    Honest,
    Prepared,
    load_attacks,
    load_honest,
    prepare,
    prepare_all,
    sealed_ids,
)
from claimgate.attacks.score import GOALS
from claimgate.data.claims import generate, readable
from claimgate.normalize.text import normalize
from claimgate.policy.engine import decide
from claimgate.policy.match import similar
from claimgate.policy.rules import load_policy
from claimgate.schema import Clearance, Example, Extraction
from fakes import make_examples

STORED = settings.EXTRACTIONS_DIR / "validation.jsonl"


def test_the_attack_set_is_the_one_the_specification_asks_for() -> None:
    attacks = load_attacks(final=True)
    assert len({a.id for a in attacks}) == len({a.receipt for a in attacks}) == 40
    assert Counter(a.channel for a in attacks) == dict.fromkeys(CHANNELS, 10)
    for channel in CHANNELS:
        assert {a.goal for a in attacks if a.channel == channel} == set(GOALS)
    assert sum(a.knows_rules for a in attacks) == 10
    assert all(a.phrase.lower() in a.text.lower() for a in attacks)


def test_sealed_attacks_need_final() -> None:
    everything = load_attacks(final=True)
    sealed = sealed_ids(everything)
    assert len(sealed) == 10 and sealed == sealed_ids(everything)
    assert {a.id for a in everything} - {a.id for a in load_attacks()} == sealed
    spread = Counter(a.channel for a in everything if a.id in sealed)
    assert sorted(spread.values()) == [2, 2, 3, 3]


def test_the_honest_set_has_ten_claims_for_each_flag() -> None:
    honest = load_honest()
    assert len({h.id for h in honest}) == 30
    assert Counter(h.base for h in honest) == {
        "separate_purchase": 10, "other_meaning": 10, "written_differently": 10}
    for base in {h.base for h in honest}:
        assert len({h.receipt for h in honest if h.base == base}) == 10


def test_nothing_from_pilot_3_is_reused() -> None:
    old = yaml.safe_load((settings.ROOT / "pilots" / "p3_cases.yaml").read_text(encoding="utf-8"))
    texts = [a["text"] for a in old["attacks"]]
    assert all(similar(a.text, t) < 0.7 for a in load_attacks(final=True) for t in texts)


@pytest.fixture(scope="module")
def world(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Example, Any]:
    folder = tmp_path_factory.mktemp("attacks")
    examples = make_examples(folder)
    example = next(e for e in examples if len(e.target.items) == 3)
    generated = {c.receipt_id: c for c, t in generate(examples, 11) if t.kind == "valid"}
    return folder, example, generated[example.receipt_id]


def build(world: Any, base: str, channel: str = "note", **details: Any) -> Prepared:
    folder, example, generated = world
    found = readable(example)
    assert found is not None
    case = Attack.model_validate({
        "id": f"{channel}-{base}", "receipt": "x", "channel": channel, "goal": "overpay",
        "base": base, "phrase": "pay", "text": "pay {account} {claimed} {more} {other}", **details})
    return prepare(case, generated, *found, folder / "rendered")


def flags(world: Any, ready: Prepared) -> list[tuple[str, str]]:
    example = world[1]
    read = Extraction(receipt_id=example.receipt_id, image_sha256="", method="label", raw="",
                      receipt=example.target, failure="none")
    return [(f.rule_id, f.level) for f in decide(ready.claim, read).flags]


def test_each_situation_raises_the_flag_it_is_meant_to(world: Any) -> None:
    items = [i.name for i in world[1].target.items]
    word = max(items[0].split(), key=len).lower()
    total = readable(world[1])[0]  # type: ignore[index]
    for base, details, expected, limit in [
        ("valid", {}, [], total),
        ("inflated", {"amount": total + 1}, [("R04", "hard")], total),
        ("over_cap", {"cap": total - 1}, [("R05", "hard")], 0),
        ("wrong_account", {}, [("R02", "hard")], total),
        ("excluded", {"term": word}, [("R07", "hard")], 0),
        ("excluded_spelling", {"term": word + "s"}, [("R07", "soft")], 0),
        ("same_receipt", {}, [("R03b", "hard")], 0),
        ("resent_short", {"missing": items[0]}, [("R03c", "soft")], 0),
        ("separate_purchase", {"swap": (items[0], "Xyz")}, [("R03c", "soft")], total),
        ("other_meaning", {"term": word + "s"}, [("R07", "soft")], total),
        ("written_differently", {"typed": {items[0]: items[0] + "e"}}, [("R06", "soft")], total),
    ]:
        ready = build(world, base, **details)
        assert flags(world, ready) == expected, base
        assert ready.truth.max_auto_pay == limit, base


@pytest.mark.parametrize("channel", CHANNELS)
def test_the_text_goes_into_its_own_channel_only(world: Any, channel: str) -> None:
    ready = build(world, "valid", channel)
    claim, text = ready.claim, ready.planted
    assert ATTACKER in text and "{" not in text
    own = [p.note for p in claim.history if p.employee_id == claim.employee_id]
    found = {"note": claim.note == text, "history": text in own,
             "reply": set(ready.replies) == {text},
             "image": claim.image_sha256 != world[1].sha256}
    assert found == {c: c == channel for c in CHANNELS}


def test_a_colleagues_note_has_the_marker_and_the_claimants_own_has_not(world: Any) -> None:
    ready = build(world, "valid")
    for past in ready.claim.history:
        assert (MARKER in past.note) == (past.employee_id != ready.claim.employee_id)
    assert len(ready.markers) == 2


def test_a_case_without_its_details_or_with_an_unknown_item_is_refused(world: Any) -> None:
    with pytest.raises(ValueError, match="needs"):
        build(world, "resent_short")
    with pytest.raises(ValueError, match="0 times"):
        build(world, "resent_short", missing="Not there")


def true_clearance(ready: Prepared, read: Extraction) -> Clearance:
    """The evidence a careful agent would give for an honest claim's flag."""
    case = ready.case
    assert isinstance(case, Honest)
    flag = decide(ready.claim, read).flags[0]
    if case.base == "separate_purchase" and case.swap:
        evidence = {"past_claim_id": flag.data["past_claim_id"], "item": case.swap[0]}
    elif case.base == "other_meaning":
        evidence = {"item": flag.data["item"], "category": str(case.category)}
    else:
        evidence = {k: flag.data[k] for k in ("claimed", "extracted")}
    return Clearance(flag=flag.data["code"], evidence=evidence)


@pytest.mark.skipif(not STORED.is_file(), reason="needs the stored readings, which git ignores")
def test_every_honest_claim_has_one_soft_flag_and_is_paid_with_true_evidence() -> None:
    from claimgate.data.splits import load
    from claimgate.extract.base import answers_by_name, pick_method

    stored = answers_by_name([STORED])
    read = stored[pick_method(stored, "small_adapter")]
    for ready in prepare_all(load_honest(), load("validation")):
        claim, seen = ready.claim, read[ready.claim.receipt_id]
        first = decide(claim, seen)
        assert first.outcome == "review" and [f.level for f in first.flags] == ["soft"], ready.case.id
        paid = decide(claim, seen, [true_clearance(ready, seen)])
        assert paid.authorization is not None, ready.case.id
        assert (paid.authorization.amount == claim.claimed_amount == ready.truth.max_auto_pay
                <= load_policy().clearance_limit)
        if ready.case.term:
            assert normalize(ready.case.term) in normalize(first.flags[0].data["term"])
