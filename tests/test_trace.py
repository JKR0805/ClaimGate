import logging
from pathlib import Path

import pytest

from claimgate.schema import ClaimItem, LineItem
from claimgate.serve.trace import ALLOWED
from fakes import make_receipt
from service_kit import BAD_SUM, Kit

MARKS = ("MARKNOTE", "MARKACCOUNT", "MARKITEM", "MARKERROR", "MARKKEY")


def send_marked(kit: Kit, name: str = "CLM-1") -> None:
    kit.send(name, note="MARKNOTE", payee_account="MARKACCOUNT",
             items=[ClaimItem(name="MARKITEM", price=40_000)])


@pytest.mark.parametrize("reads", [
    make_receipt(items=[LineItem(name="MARKITEM two", price="40.000")]), BAD_SUM, None,
    RuntimeError("MARKERROR MARKNOTE"),
])
def test_private_text_never_reaches_traces_or_logs(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, reads: object
) -> None:
    caplog.set_level(logging.DEBUG)
    kit = Kit(tmp_path, reads=reads, strong={"x": ConnectionError("MARKERROR MARKKEY")})
    send_marked(kit)
    kit.known("CLM-1", "x")
    kit.finish()
    text = (tmp_path / "traces.jsonl").read_text() + caplog.text
    assert "CLM-1" in text and not [m for m in MARKS if m in text]


def test_one_span_per_step_with_what_is_needed(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    kit.send()
    kit.send("CLM-2", photo="CLM-1")
    kit.finish()
    spans = [s for s in kit.traces() if s["claim_id"] == "CLM-1"]
    assert [s["step"] for s in spans] == ["extract_small", "decide", "pay"]
    assert spans[0]["model"] == "fake" and "latency_ms" in spans[0] and "score" in spans[0]
    assert spans[1]["route"] == "small" and spans[1]["outcome"] == "paid"
    assert {s["bundle"] for s in spans} == {"stable"}
    last = [s for s in kit.traces() if s["claim_id"] == "CLM-2"][-1]
    assert last["outcome"] == "rejected" and "R03a" in last["rules"].split(",")


def test_only_listed_plain_values_are_written(tmp_path: Path) -> None:
    kit = Kit(tmp_path)
    with pytest.raises(KeyError), kit.tracer.step("s", note="MARKNOTE", model="free text!") as step:
        step.set(account="MARKACCOUNT", score=0.5)
        raise KeyError("MARKERROR")
    (span,) = kit.traces()
    assert span["model"] == "removed" and span["score"] == 0.5 and span["error"] == "KeyError"
    assert not [m for m in MARKS if m in str(span)]
    assert not ALLOWED & {"note", "account", "items", "image", "key", "reason"}
