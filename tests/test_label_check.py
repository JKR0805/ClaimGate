import json
from pathlib import Path

import pytest

from claimgate.data import label_check
from claimgate.data.splits import load_splits
from claimgate.errors import SplitError
from fakes import make_examples


def answers(examples, **changes):  # type: ignore[no-untyped-def]
    rows = {e.receipt_id: {"status": "ok"} for e in examples}
    return {"part": "validation", "splits_hash": load_splits().hash, "answers": rows | changes}


def test_page_holds_every_receipt_and_escapes_text(tmp_path: Path) -> None:
    examples = make_examples(tmp_path, 3)
    examples[0].target.items[0].name = "</script><b>x"
    page = label_check.write_page("validation", examples, tmp_path / "out" / "p.html")
    text = page.read_text(encoding="utf-8")
    assert "</script><b>" not in text and "__DATA__" not in text
    data = json.loads(text.split('type="application/json">')[1].split("</script>")[0])
    assert [r["id"] for r in data["receipts"]] == ["r000", "r001", "r002"]
    assert data["receipts"][0]["items"][0]["name"] == "</script><b>x"
    assert all((page.parent / r["image"]).is_file() for r in data["receipts"])


def test_import_keeps_original_and_corrected_values(tmp_path: Path) -> None:
    examples = make_examples(tmp_path, 3)
    source, out = tmp_path / "in.json", tmp_path / "corrections.json"
    new = {"total": "1.000", "items": [{"name": "Kopi", "count": None, "price": "1.000"}]}
    source.write_text(json.dumps(answers(
        examples, r001={"status": "corrected", "reading": new}, r002={"status": "unreadable"}
    )), encoding="utf-8")
    result = label_check.import_answers(source, examples, out)
    assert result.checked == 3 and result.unreadable == ["r002"]
    assert result.corrections["r001"].original.total == examples[1].target.total
    assert result.corrections["r001"].corrected.total == "1.000"
    with pytest.raises(SplitError, match="never overwritten"):
        label_check.import_answers(source, examples, out)


def test_import_refuses_unfinished_or_wrong_files(tmp_path: Path) -> None:
    examples = make_examples(tmp_path, 3)
    unfinished = answers(examples)
    del unfinished["answers"]["r002"]
    same = label_check._original(examples[0]).model_dump()
    bad = [
        unfinished, answers(examples) | {"splits_hash": "x"}, answers(examples) | {"part": "test"},
        answers(examples, r000={"status": "corrected"}),
        answers(examples, r000={"status": "corrected", "reading": same}),
    ]
    for number, content in enumerate(bad):
        source = tmp_path / f"{number}.json"
        source.write_text(json.dumps(content), encoding="utf-8")
        with pytest.raises(SplitError):
            label_check.import_answers(source, examples, tmp_path / "c.json")
    assert not (tmp_path / "c.json").exists()
