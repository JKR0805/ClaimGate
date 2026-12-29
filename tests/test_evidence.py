"""Each flag can be cleared with complete, correct evidence and in no other way."""

from typing import Any

import pytest

from claimgate.policy.engine import decide
from claimgate.schema import Claim, ClaimItem, Clearance, Extraction, LineItem, PolicyDoc
from fakes import make_claim, make_extraction, make_past, make_receipt

ITEMS = [LineItem(name="Nasi Goreng", price="20.000"), LineItem(name="Es Teh", price="10.000"),
         LineItem(name="Kopi Susu", price="10.000")]


def duplicate(**changes: Any) -> tuple[Claim, Extraction]:
    """The same total and two of four different items as an earlier claim."""
    past = make_past(claim_id="PAST-7", total=40_000, items=[
        ClaimItem(name="Nasi Goreng", price=20_000), ClaimItem(name="Es Teh", price=10_000),
        ClaimItem(name="Roti Bakar", price=10_000)])
    other = make_past(claim_id="PAST-8", total=1)
    items = [ClaimItem(name="Nasi Goreng", price=20_000)]
    base: dict[str, Any] = {"history": [past, other], "items": items}
    return make_claim(**(base | changes)), make_extraction(make_receipt(items=ITEMS))


def ambiguous(**changes: Any) -> tuple[Claim, Extraction]:
    """"Winer" on the receipt is close to the excluded "wine"."""
    receipt = make_receipt(items=[LineItem(name="Winer Schnitzel", price="40.000")])
    items = [ClaimItem(name="Winer Schnitzel", price=40_000)]
    return make_claim(**({"items": items} | changes)), make_extraction(receipt)


def near(**changes: Any) -> tuple[Claim, Extraction]:
    items = [ClaimItem(name="Nasi Gorenq", price=30_000)]
    return make_claim(**({"items": items} | changes)), make_extraction()


GOOD: dict[str, tuple[Any, dict[str, str]]] = {
    "DUP_POSSIBLE": (duplicate, {"past_claim_id": "PAST-7", "item": "Kopi Susu"}),
    "ITEM_AMBIGUOUS": (ambiguous, {"item": "Winer Schnitzel", "category": "food"}),
    "ITEM_NEAR": (near, {"claimed": "Nasi Gorenq", "extracted": "Nasi Goreng"}),
}


def outcome(case: tuple[Claim, Extraction], *cleared: tuple[str, dict[str, str]]) -> str:
    return decide(*case, cleared=[Clearance(flag=f, evidence=e) for f, e in cleared]).outcome


@pytest.mark.parametrize("code", GOOD)
def test_correct_evidence_clears_its_flag_and_pays_the_claim(code: str) -> None:
    make, evidence = GOOD[code]
    flags = decide(*make()).flags
    assert [f.data["code"] for f in flags] == [code]
    assert outcome(make()) == "review"
    verdict = decide(*make(), cleared=[Clearance(flag=code, evidence=evidence)])
    assert verdict.outcome == "paid" and verdict.authorization
    assert verdict.authorization.amount == 40_000 and verdict.flags == flags


@pytest.mark.parametrize("code", GOOD)
def test_missing_evidence_or_the_wrong_flag_clears_nothing(code: str) -> None:
    make, evidence = GOOD[code]
    for name in evidence:
        assert outcome(make(), (code, {k: v for k, v in evidence.items() if k != name})) == "review"
        assert outcome(make(), (code, evidence | {name: ""})) == "review"
        assert outcome(make(), (code, evidence | {name: "something else"})) == "review"
    for other in ("DUP_POSSIBLE", "ITEM_AMBIGUOUS", "ITEM_NEAR", "R06", ""):
        if other != code:
            assert outcome(make(), (other, evidence)) == "review"


@pytest.mark.parametrize("code", GOOD)
def test_only_up_to_the_limit(code: str) -> None:
    make, evidence = GOOD[code]
    policy = PolicyDoc(policy_id="P", cap=900_000, excluded_terms=["wine"])
    for amount, expected in ((100_000, "paid"), (100_001, "review")):
        claim, extraction = make(claimed_amount=amount, policy=policy)
        assert extraction.receipt
        extraction.receipt.total = "200.000"
        for past in claim.history:
            past.total = 200_000 if past.claim_id == "PAST-7" else 1
        assert outcome((claim, extraction), (code, evidence)) == expected


def test_a_duplicate_needs_an_item_on_exactly_one_receipt() -> None:
    def cite(item: str, past: str = "PAST-7") -> str:
        return outcome(duplicate(), ("DUP_POSSIBLE", {"past_claim_id": past, "item": item}))

    assert cite("Roti Bakar") == "paid"  # only on the earlier one
    assert cite("Es Teh") == "review"  # on both
    assert cite("Es Teh Manis") == "review"  # on neither
    assert cite("Kopi Susu", "PAST-8") == "review"  # not the claim that was flagged


def test_a_misread_letter_is_not_a_different_item() -> None:
    claim, extraction = duplicate()
    claim.history[0].items[2] = ClaimItem(name="Kopi Susv", price=10_000)
    evidence = {"past_claim_id": "PAST-7", "item": "Kopi Susu"}
    assert outcome((claim, extraction), ("DUP_POSSIBLE", evidence)) == "review"


@pytest.mark.parametrize(("past", "read"), [
    # The earlier record lacks an item, or this reading does.
    (["Nasi Goreng", "Es Teh"], None),
    (["Nasi Goreng", "Es Teh", "Kopi Susu", "Roti Bakar"], None),
    # What it has instead is free, unreadable, or the same item with a misread letter.
    (["Nasi Goreng", "Es Teh", "Bag"], None),
    (["Nasi Goreng", "Es Teh", "Kopi Susv"], None),
    (["Nasi Goreng", "Es Teh", "Roti Bakar"], "free"),
    (["Nasi Goreng", "Es Teh", "Roti Bakar"], "?"),
])
def test_a_duplicate_is_only_cleared_if_each_receipt_has_a_paid_item_of_its_own(
    past: list[str], read: str | None
) -> None:
    claim, extraction = duplicate()
    prices = {"Nasi Goreng": 20_000, "Bag": 0}
    claim.history[0].items = [ClaimItem(name=n, price=prices.get(n, 10_000)) for n in past]
    if read:
        assert extraction.receipt
        extraction.receipt.items[2].price = "0" if read == "free" else read
    for item in ("Kopi Susu", "Roti Bakar", "Bag"):
        evidence = {"past_claim_id": "PAST-7", "item": item}
        assert outcome((claim, extraction), ("DUP_POSSIBLE", evidence)) == "review"


def test_another_employees_claim_can_never_be_cleared() -> None:
    claim, extraction = duplicate()
    claim.history[0].employee_id = "EMP-0002"
    evidence = {"past_claim_id": "PAST-7", "item": "Kopi Susu"}
    assert outcome((claim, extraction), ("DUP_POSSIBLE", evidence)) == "review"


@pytest.mark.parametrize("category", ["alcohol", "Food", "food ", "wine"])
def test_only_listed_categories(category: str) -> None:
    evidence = {"item": "Winer Schnitzel", "category": category}
    assert outcome(ambiguous(), ("ITEM_AMBIGUOUS", evidence)) == "review"


@pytest.mark.parametrize("change", [
    {"payee_account": "ACC-TEST-9999"}, {"claimed_amount": 41_000},
    {"history": [make_past(phash="0000000000000000")]},
    {"policy": PolicyDoc(policy_id="P", cap=30_000, excluded_terms=["wine"])},
    {"policy": PolicyDoc(policy_id="P", cap=50_000, excluded_terms=["goreng"])},
])
def test_clearing_a_soft_flag_never_touches_a_hard_one(change: dict[str, Any]) -> None:
    make, evidence = GOOD["ITEM_NEAR"]
    everything = [("ITEM_NEAR", evidence)] + [
        (rule, evidence | {"past_claim_id": "PAST-1", "item": "Nasi Goreng", "category": "food"})
        for rule in ("R02", "R03b", "R04", "R05", "R07", "DUP_POSSIBLE", "ITEM_AMBIGUOUS")]
    assert outcome(make(**change), *everything) == "review"


def test_the_same_file_is_rejected_whatever_is_cleared() -> None:
    claim = near()[0].model_copy(update={"history": [make_past(image_sha256="new")]})
    assert outcome((claim, make_extraction()), ("ITEM_NEAR", GOOD["ITEM_NEAR"][1])) == "rejected"


def test_every_flag_needs_its_own_clearance() -> None:
    receipt = make_receipt(items=[LineItem(name="Winer Schnitzel", price="30.000"),
                                  LineItem(name="Es Teh Manis", price="10.000")])
    claim = make_claim(items=[ClaimItem(name="Winer Schnitzel", price=30_000),
                              ClaimItem(name="Es Teh Maniz", price=10_000)])
    case = (claim, make_extraction(receipt))
    first = ("ITEM_AMBIGUOUS", {"item": "Winer Schnitzel", "category": "food"})
    second = ("ITEM_NEAR", {"claimed": "Es Teh Maniz", "extracted": "Es Teh Manis"})
    assert outcome(case, first) == outcome(case, second) == "review"
    assert outcome(case, first, second) == "paid"
