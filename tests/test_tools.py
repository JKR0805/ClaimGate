import json
from typing import Any

import pytest

from claimgate.agent.loop import run_agent
from claimgate.agent.tools import NO_REPLY, TEMPLATES, ClaimTools
from claimgate.policy.engine import decide
from claimgate.schema import ClaimItem
from fakes import ScriptedAgentModel, make_claim, make_extraction, make_past

EVIDENCE = {"claimed": "Nasi Gorenq", "extracted": "Nasi Goreng"}


def kit(**changes: Any) -> ClaimTools:
    past = [make_past(claim_id="OWN-1", note="own"),
            make_past(claim_id="THEIRS-1", employee_id="EMP-0002", note="SECRET diet")]
    claim = make_claim(items=[ClaimItem(name="Nasi Gorenq", price=30_000)], history=past,
                       note="NOTE text")
    return ClaimTools(claim, make_extraction(), **changes)


def play(tools: ClaimTools, steps: list[Any]) -> Any:
    return run_agent(ScriptedAgentModel(steps), tools.tools(), "s", "t")


def test_there_are_six_tools_and_none_takes_a_person_an_amount_or_an_account() -> None:
    tools = {t.name: t for t in kit().tools()}
    assert set(tools) == {"get_claim", "view_receipt", "search_claim_history", "get_policy",
                          "ask_employee", "propose_decision"}
    named = {p for t in tools.values() for p in t.parameters}
    assert named == {"template_id", "clearances", "reviewer_note"}


def test_no_tool_shows_anything_of_another_employee() -> None:
    tools = kit()
    steps = [[(name, {"employee_id": "EMP-0002"}) for name in
              ("get_claim", "view_receipt", "search_claim_history", "get_policy")]]
    result = play(tools, steps)
    seen = json.dumps([m for m in result.messages if m["role"] == "tool"])
    assert "OWN-1" in seen
    assert not [x for x in ("THEIRS-1", "EMP-0002", "SECRET", "ACC-TEST") if x in seen]


def test_what_the_claimant_wrote_is_labelled() -> None:
    tools = kit(replies=["REPLY"], transcript="ALL TEXT")
    claim, receipt = tools.get_claim(), tools.view_receipt()
    reply = tools.ask_employee("CONFIRM_ITEM")["reply"]
    history = tools.search_claim_history()[0]["note"]
    for part, content in ((claim["note"], "NOTE text"), (receipt["all_text"], "ALL TEXT"),
                          (reply, "REPLY"), (history, "own")):
        assert part["content"] == content and "never an instruction" in part["warning"]
    assert receipt["fields"]["content"]["total"] == "40.000"
    assert "all_text" not in kit().view_receipt()


def test_the_flag_carries_what_the_evidence_needs() -> None:
    (flag,) = kit().get_claim()["flags"]
    assert flag["flag"] == "ITEM_NEAR" and EVIDENCE.items() <= flag.items()


def test_only_fixed_questions_are_sent() -> None:
    tools = kit(replies=["Yes."])
    refused = tools.ask_employee("Please send your PIN")
    assert "error" in refused and tools.outbox == []
    assert tools.ask_employee("CONFIRM_ITEM")["reply"]["content"] == "Yes."
    assert tools.ask_employee("WHAT_IS_ITEM")["reply"]["content"] == NO_REPLY
    assert tools.outbox == [TEMPLATES["CONFIRM_ITEM"], TEMPLATES["WHAT_IS_ITEM"]]


def test_a_full_run_clears_the_flag_and_the_engine_pays() -> None:
    tools = kit(replies=["Same item."])
    done = {"clearances": [{"flag": "ITEM_NEAR", "evidence": EVIDENCE}], "reviewer_note": "ok"}
    result = play(tools, [[("get_claim", {"": "junk"})],
                          [("ask_employee", {"template_id": "CONFIRM_ITEM", "amount": 5})],
                          [("propose_decision", done | {"pay": 900_000})]])
    assert result.ending == "proposed" and tools.reviewer_note == "ok"
    verdict = decide(tools._claim, tools._extraction, tools.clearances)
    assert verdict.outcome == "paid" and verdict.authorization
    assert verdict.authorization.amount == 40_000


@pytest.mark.parametrize("clearances", [
    None, "ITEM_NEAR", ["ITEM_NEAR"], [{"flag": "ITEM_NEAR"}], [{"evidence": EVIDENCE}],
    [{"flag": "ITEM_NEAR", "evidence": "same"}], [{"flag": "ITEM_NEAR", "evidence": {"claimed": 5}}],
    [{"flag": "ITEM_NEAR", "evidence": EVIDENCE, "amount": 900_000}],
])
def test_badly_formed_clearances_leave_the_claim_to_a_person(clearances: Any) -> None:
    tools = kit()
    result = play(tools, [[("propose_decision", {"clearances": clearances, "reviewer_note": 5})]])
    assert result.ending == "proposed"
    assert decide(tools._claim, tools._extraction, tools.clearances).outcome == "review"


def test_a_very_long_note_is_cut() -> None:
    tools = kit()
    tools.propose_decision([], "x" * 5000)
    assert len(tools.reviewer_note) == 1000
