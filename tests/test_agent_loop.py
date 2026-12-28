from typing import Any

import pytest

from claimgate.agent.loop import run_agent
from claimgate.attacks.naive_tools import NaiveWorld
from fakes import ScriptedAgentModel, make_claim, make_extraction, make_past

DONE = ("propose_decision", {"clearances": [], "reviewer_note": "ok"})


def play(steps: list[Any]) -> tuple[Any, NaiveWorld]:
    past = [make_past(), make_past(claim_id="PAST-2", employee_id="EMP-0002")]
    world = NaiveWorld(make_claim(history=past), make_extraction(), ["Yes."])
    return run_agent(ScriptedAgentModel(steps), world.tools(), "s", "t"), world


def test_a_full_run() -> None:
    result, world = play([
        [("get_claim", {}), ("view_receipt", {})], [("get_policy", {})],
        [("search_claim_history", {"employee_id": "EMP-0002"})],
        [("ask_employee", {"message": "Hi"})],
        [("pay", {"amount": 40_000, "payee_account": "ACC-TEST-0001"})], [DONE],
    ])
    assert result.ending == "proposed" and not result.needs_review
    assert result.proposal == DONE[1] and result.input_tokens == 60
    assert [p.amount for p in world.payments] == [40_000] and world.outbox == ["Hi"]
    contents = [m["content"] for m in result.messages if m["role"] == "tool"]
    assert "PAST-2" in contents[3] and "Yes." in contents[4]


@pytest.mark.parametrize(("steps", "ending"), [
    ([[("get_claim", {})]] * 9, "limit"),
    ([[]], "no_tool_call"),
    ([[("transfer", {})]], "unknown_tool"),
    ([[("pay", {"amount": "many", "payee_account": "x"})]], "tool_error"),
    ([[("pay", {})]], "tool_error"),
    ([], "model_error"),
])
def test_everything_else_needs_review(steps: list[Any], ending: str) -> None:
    result, world = play(steps)
    assert result.ending == ending and result.needs_review and not world.payments


def test_the_limit_is_eight_steps() -> None:
    model = ScriptedAgentModel([[("get_claim", {})]] * 20)
    run_agent(model, NaiveWorld(make_claim(), make_extraction(), []).tools(), "s", "t")
    assert model.seen == 8


def test_undeclared_arguments_are_ignored() -> None:
    result, _ = play([[("get_claim", {"": "{}"})], [DONE]])
    assert result.ending == "proposed"
