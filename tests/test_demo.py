"""The demo page must show what the real rules decide."""

from pathlib import Path

import pytest
from pilots import make_demo

from claimgate import settings
from claimgate.data.cord import index_path


def test_the_page_is_complete_and_loads_nothing_from_other_sites() -> None:
    page = (make_demo.FOLDER / "index.html").read_text(encoding="utf-8")
    for tag in ('src="http', "@import", 'rel="stylesheet" href="http', "fetch("):
        assert tag not in page
    for name in make_demo.CROPS:
        assert (make_demo.FOLDER / "photos" / f"{name}.jpg").is_file()


@pytest.mark.skipif(not index_path("validation").is_file(), reason="needs `claimgate data prepare`")
def test_the_examples_are_what_the_rules_decide() -> None:
    found = make_demo.build()
    stored = Path(make_demo.FOLDER / "examples.js").read_text(encoding="utf-8")
    assert stored == make_demo.text(found)
    assert [[(r["outcome"], r["amount"]) for r in e["runs"]] for e in found] == [
        [("paid", 56000)], [("rejected", 0)], [("review", 0)], [("review", 0)],
        [("paid", 16500000), ("review", 0), ("paid", 165000)], [("review", 0), ("paid", 62000)]]
    record = settings.ROOT / "results" / "test" / "printed_amounts.md"
    assert "cord-test-0043, valid): paid 16,500,000" in record.read_text(encoding="utf-8")
