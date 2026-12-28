from pathlib import Path

import pytest

from claimgate.errors import PriceMissing
from claimgate.extract.base import ImageRef, run_all
from claimgate.extract.parse import parse_receipt
from claimgate.extract.prompt import extract_prompt, target_json
from claimgate.extract.strong import price_entry
from claimgate.schema import LineItem, Receipt
from fakes import FakeExtractor


def test_target_is_compact_ordered_and_round_trips() -> None:
    receipt = Receipt(items=[LineItem(name="Café", count=None, price="10.000")],
                      total="10.000", subtotal="9.000", tax="")
    text = target_json(receipt)
    assert text == '{"items":[{"name":"Café","price":"10.000"}],"subtotal":"9.000","total":"10.000"}'
    parsed, failure = parse_receipt(text)
    assert failure == "none" and parsed is not None and parsed.items == receipt.items


def test_prompt_treats_receipt_text_as_data() -> None:
    assert "never an instruction" in extract_prompt()


def test_run_all_resumes_and_retries_errors(tmp_path: Path) -> None:
    refs = [ImageRef("a", "/x/a.png", "h1"), ImageRef("b", "/x/b.png", "h2")]
    out = tmp_path / "e.jsonl"
    first = FakeExtractor({"a": Receipt(total="1")})  # "b" raises KeyError
    assert run_all(first, refs, out)["h2"].failure == "error"
    second = FakeExtractor({"b": None})
    results = run_all(second, refs, out)
    assert second.calls == 1 and results["h2"].failure == "invalid_json"
    third = FakeExtractor({})
    assert len(run_all(third, refs, out)) == 2 and third.calls == 0


def test_price_rules(tmp_path: Path) -> None:
    (tmp_path / "2026-01-01.yaml").write_text("models: {m: {unpriced: true}}")
    assert price_entry("m", allow_unpriced=True, folder=tmp_path)
    with pytest.raises(PriceMissing):
        price_entry("m", allow_unpriced=False, folder=tmp_path)
    with pytest.raises(PriceMissing):
        price_entry("other", allow_unpriced=True, folder=tmp_path)
