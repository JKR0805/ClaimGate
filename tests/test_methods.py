import json
from pathlib import Path

import pytest

from claimgate.errors import TrainingGuardError
from claimgate.evaluate.table import method_table
from claimgate.extract.donut import parse_tree
from claimgate.extract.methods import build
from claimgate.schema import Extraction
from claimgate.train.merge import differing_receipts, merge_and_compare
from fakes import make_examples


def test_donut_tree() -> None:
    tree = {"menu": {"nm": "Kopi", "cnt": "1", "price": "10.000"},
            "total": [{"total_price": "10.000", "cashprice": "20.000"}]}
    receipt, failure = parse_tree(json.loads(json.dumps(tree)))
    assert failure == "none" and receipt is not None
    assert (receipt.items[0].name, receipt.total, receipt.cash) == ("Kopi", "10.000", "20.000")
    assert parse_tree([{"menu": tree["menu"]}, {"total": tree["total"]}])[0] == receipt
    assert parse_tree({"text_sequence": "x"}) == (None, "invalid_json")
    assert parse_tree([]) == (None, "empty")


def test_method_names_are_checked() -> None:
    for name, adapter in (("nope", None), ("small_adapter", None), ("donut", Path("x"))):
        with pytest.raises(ValueError):
            build(name, adapter)


def test_table_compares_only_complete_methods(tmp_path: Path) -> None:
    examples = make_examples(tmp_path, 4)

    def rows(method: str, n: int) -> list[Extraction]:
        return [Extraction(receipt_id=e.receipt_id, image_sha256=e.sha256, method=method, raw="",
                           receipt=e.target, failure="none", latency_ms=2000)
                for e in examples[:n]]

    table = method_table(examples, [*rows("good", 4), *rows("partial", 2)])
    assert "| good | 1.000 (1.000 to 1.000) | 100% | 100% | 100% | 2.0 |" in table
    assert "partial: 2 of 4" in table and "| partial" not in table
    broken = [r.model_copy(update={"failure": "error", "receipt": None}) for r in rows("bad", 4)]
    assert "bad: 0 of 4" in method_table(examples, broken)


def test_merge_guards(tmp_path: Path) -> None:
    assert differing_receipts({"a": "1", "b": "2"}, {"a": "1", "b": "3"}) == ["b"]
    with pytest.raises(ValueError):
        differing_receipts({"a": "1"}, {})
    with pytest.raises(TrainingGuardError):
        merge_and_compare(tmp_path, make_examples(tmp_path, 1, part="train"), tmp_path / "o")
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("keep")
    with pytest.raises(FileExistsError):
        merge_and_compare(tmp_path, [], tmp_path / "full")
