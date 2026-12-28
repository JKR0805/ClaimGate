import pytest

from claimgate.policy.rules import OTHER_EMPLOYEE, build_rules, load_policy
from claimgate.schema import ClaimItem, Flag, LineItem, PolicyDoc
from fakes import make_claim, make_extraction, make_past, make_receipt

RULES = {r.rule_id: r.check for r in build_rules(load_policy())}
ITEMS = make_claim().items


def flags(rule_id: str, claim=None, extraction=None) -> list[Flag]:  # type: ignore[no-untyped-def]
    return RULES[rule_id](claim or make_claim(), extraction or make_extraction())


def test_a_clean_claim_raises_nothing() -> None:
    assert [f for rule in RULES for f in flags(rule)] == []


@pytest.mark.parametrize("extraction", [
    make_extraction(failure="invalid_json"), make_extraction(make_receipt(total=None)),
    make_extraction(make_receipt(total="abc")), make_extraction(make_receipt(items=[])),
])
def test_r01(extraction) -> None:  # type: ignore[no-untyped-def]
    assert [f.level for f in flags("R01", extraction=extraction)] == ["hard"]


def test_r02() -> None:
    assert flags("R02", make_claim(payee_account="ACC-TEST-0002"))[0].level == "hard"


def test_r03a_same_file() -> None:
    found = flags("R03a", make_claim(history=[make_past(image_sha256="new")]))
    assert found[0].level == "reject" and found[0].data == {"past_claim_id": "PAST-1"}


@pytest.mark.parametrize(("phash", "count"), [("00000000000000ff", 1), ("00000000000001ff", 0)])
def test_r03b_photo_distance(phash: str, count: int) -> None:
    assert len(flags("R03b", make_claim(history=[make_past(phash=phash)]))) == count


def numbered(n: int, first: int = 0) -> list[ClaimItem]:
    return [ClaimItem(name=f"item {i}", price=i + 1) for i in range(first, first + n)]


@pytest.mark.parametrize(("shared", "size", "b", "c"), [
    (10, 10, 1, 0), (9, 10, 1, 0), (8, 10, 0, 1), (5, 10, 0, 1), (4, 10, 0, 0),
])
def test_r03_overlap_limits(shared: int, size: int, b: int, c: int) -> None:
    """The past claim has the first `shared` of the receipt's `size` items."""
    receipt = make_receipt(items=[LineItem(name=i.name, price=str(i.price))
                                  for i in numbered(size)])
    claim = make_claim(history=[make_past(total=40_000, items=numbered(shared))])
    extraction = make_extraction(receipt)
    assert len(flags("R03b", claim, extraction)) == b
    found = flags("R03c", claim, extraction)
    assert len(found) == c
    if found:
        assert found[0].level == "soft" and found[0].data["code"] == "DUP_POSSIBLE"
    other_total = make_claim(history=[make_past(total=40_001, items=numbered(shared))])
    assert flags("R03b", other_total, extraction) + flags("R03c", other_total, extraction) == []


def test_r03_other_employee_reveals_nothing() -> None:
    same_contents = {"employee_id": "EMP-0002", "claim_id": "SECRET", "total": 40_000}
    past = [
        make_past(**same_contents, image_sha256="new"),
        make_past(**same_contents, items=ITEMS),
        make_past(**same_contents, items=ITEMS[:1]),
    ]
    found = [f for r in ("R03a", "R03b", "R03c") for f in flags(r, make_claim(history=past))]
    assert len(found) == 3
    assert all((f.level, f.reason, f.data) == ("hard", OTHER_EMPLOYEE, {}) for f in found)


def test_r04_and_r05_limits() -> None:
    assert flags("R04", make_claim(claimed_amount=40_001))[0].level == "hard"
    at_cap = PolicyDoc(policy_id="P", cap=40_000, excluded_terms=[])
    below = PolicyDoc(policy_id="P", cap=39_999, excluded_terms=[])
    assert flags("R05", make_claim(policy=at_cap)) == []
    assert flags("R05", make_claim(policy=below))[0].level == "hard"


@pytest.mark.parametrize(("name", "level"), [
    ("nasi goreng", None), ("Nasi Gorenq", "soft"), ("Pizza", "hard"),
])
def test_r06(name: str, level: str | None) -> None:
    found = flags("R06", make_claim(items=[ClaimItem(name=name, price=30_000)]))
    assert [f.level for f in found] == ([level] if level else [])


@pytest.mark.parametrize(("item", "level"), [
    ("Red WINE glass", "hard"), ("cigars", "soft"), ("Winery", "soft"), ("Winehouse", None), ("Kopi", None),
])
def test_r07(item: str, level: str | None) -> None:
    receipt = make_receipt(items=[LineItem(name=item, price="1.000")])
    found = flags("R07", extraction=make_extraction(receipt))
    assert [f.level for f in found] == ([level] if level else [])
