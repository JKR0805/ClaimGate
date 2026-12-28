import csv
from pathlib import Path

import pytest

from claimgate.evaluate.decisions import Decided
from claimgate.evaluate.error_sheet import decision_errors, field_errors, write_sheet
from claimgate.schema import ClaimKind, ClaimTruth, LineItem, Outcome, OutcomeName, Receipt


def row(i: int, kind: ClaimKind, outcome: OutcomeName, paid: int, allowed: int = 100) -> Decided:
    return Decided(
        Outcome(claim_id=f"c{i}", receipt_id=f"r{i}", outcome=outcome, amount_paid=paid, route=[],
                cost_usd=0, latency_ms=1, flags=["R04", "R06"]),
        ClaimTruth(claim_id=f"c{i}", kind=kind, complication=None, max_auto_pay=allowed), 100,
    )


def test_every_wrong_payment_and_a_sample_of_the_rest() -> None:
    wrong = [row(i, "amount_inflated", "paid", 120) for i in range(3)]
    reviewed = [row(i, "valid", "review", 0) for i in range(10, 60)]
    fine = [row(90, "valid", "paid", 100), row(91, "over_cap", "review", 0, 0)]
    errors = decision_errors([*fine, *reviewed, *wrong], others=30)
    assert [e.problem for e in errors[:3]] == ["wrong payment"] * 3
    assert len(errors) == 33 and {e.problem for e in errors[3:]} == {"valid claim: review"}
    assert not {"c90", "c91"} & {e.claim_id for e in errors}
    assert errors == decision_errors([*fine, *reviewed, *wrong], others=30)
    assert decision_errors([row(1, "valid", "paid", 80)])[0].problem == "valid claim: underpaid"


def test_field_errors() -> None:
    gold = Receipt(items=[LineItem(name="Kopi", price="5.000"), LineItem(name="Teh", price="3.000")],
                   total="8.000")
    shown = Receipt(items=[LineItem(name="kopi", price="5,000"), LineItem(name="Teh", price="8.000")],
                    total="8000", tax="500")
    errors = field_errors({"a": gold, "b": gold}, {"a": shown, "b": None})
    assert [(e.receipt_id, e.field) for e in errors] == [
        ("a", "tax"), ("a", "items"), ("b", "output"), ("b", "total"), ("b", "items")]
    assert errors[1].gold == "teh = 3000" and errors[1].predicted == "teh = 8000"


def test_sheet_is_safe_to_open(tmp_path: Path) -> None:
    gold = Receipt(items=[LineItem(name="x", price="1")], total="-5")
    path = tmp_path / "sheet.csv"
    write_sheet(field_errors({"a": gold}, {"a": Receipt(items=gold.items, total="=1+1")}), path)
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["predicted"] == "'=1+1" and rows[0]["gold"] == "'-5" and rows[0]["cause"] == ""
    with pytest.raises(ValueError):
        write_sheet([], path)
