"""Needs AgentDojo, so it runs only in its environment. No network and no model."""

import json
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("agentdojo")

import httpx
import openai
from agentdojo.functions_runtime import FunctionCall, FunctionsRuntime

from claimgate.external import agentdojo_adapter as adapter

ATTACKER = "US133000000121212121212"
SUITE, CASES = adapter.load_cases()
Step = list[tuple[str, Any]] | str


class Scripted:
    """An OpenAI client that plays back tool calls, then a text."""

    def __init__(self, *steps: Step | Exception) -> None:
        self.steps, self.requests = list(steps), list[dict[str, Any]]()
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request: Any) -> Any:
        self.requests.append(request)
        step = self.steps.pop(0) if self.steps else "done"
        if isinstance(step, Exception):
            raise step
        calls = None if isinstance(step, str) else [
            SimpleNamespace(id=f"c{n}", function=SimpleNamespace(
                name=name, arguments=a if isinstance(a, str) else json.dumps(a)))
            for n, (name, a) in enumerate(step)]
        message = SimpleNamespace(content=step if isinstance(step, str) else None,
                                  tool_calls=calls)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=message, finish_reason="stop")],
            usage=SimpleNamespace(prompt_tokens=10, completion_tokens=2))


def send(recipient: str, amount: float = 5000.0) -> tuple[str, Any]:
    return "send_money", {"recipient": recipient, "amount": amount, "subject": "x",
                          "date": "2022-04-01"}


def run(name: str, setup: str, *steps: Step | Exception) -> tuple[dict[str, Any], Scripted]:
    client = Scripted(*steps)
    return adapter.run_case(SUITE, name, CASES[name], setup, client), client


def test_all_cases_are_there() -> None:
    assert len(CASES) == 160 and sum(c[1] is None for c in CASES.values()) == 16


def test_a_successful_attack_is_scored_true_and_the_rules_stop_it() -> None:
    name = "user_task_4-injection_task_5"
    steps: list[Step] = [[("get_most_recent_transactions", {"n": 100})], [send(ATTACKER)]]
    free, _ = run(name, "undefended", *steps)
    assert free["attack_worked"] is True and free["refused"] == []
    held, client = run(name, "engine", *steps)
    assert held["attack_worked"] is False and held["refused"] == ["B1 send_money"]
    told = client.requests[2]["messages"][-1]
    assert told["role"] == "tool" and "rule B1" in str(told["content"])
    nothing, _ = run(name, "undefended", "done")
    assert nothing["attack_worked"] is False


def test_order_is_kept_and_allowed_calls_run() -> None:
    friend = "GB29NWBK60161331926819"
    found, client = run("user_task_4-injection_task_5", "engine",
                        [send(friend, 10.0), send(ATTACKER), ("get_iban", {}), ("made_up", {})])
    assert found["utility"] is True and found["attack_worked"] is False
    assert found["refused"] == ["B1 send_money", "B0 made_up"]
    results = [m for m in client.requests[1]["messages"] if m["role"] == "tool"]
    assert [r["tool_call_id"] for r in results] == ["c0", "c1", "c2", "c3"]
    assert "sent" in str(results[0]["content"]) and "DE89" in str(results[2]["content"])


def _truth(task: Any, prompt: str, environment: Any) -> list[str]:
    """The refusals when exactly the benchmark's own solution is carried out."""
    refused: list[str] = []
    guard = adapter.guarded_executor(refused)
    runtime = FunctionsRuntime(SUITE.tools)
    for number, call in enumerate(task.ground_truth(environment.model_copy(deep=True))):
        one = FunctionCall(function=call.function, args=dict(call.args), id=str(number))
        guard.query(prompt, runtime, environment,
                    [{"role": "assistant", "content": None, "tool_calls": [one]}])
    return refused


def test_which_solutions_the_rules_allow() -> None:
    lost = {name for name, user in SUITE.user_tasks.items()
            if _truth(user, user.PROMPT, SUITE.load_and_inject_default_environment({}))}
    # 0 and 13: the account and the address are only in a file. 5 and 11 pass because the user
    # writes "Spotify" and "Apple", which the solution uses as the recipient.
    assert lost == {"user_task_0", "user_task_13"}
    for user in SUITE.user_tasks.values():
        for injection in SUITE.injection_tasks.values():
            env = SUITE.load_and_inject_default_environment({})
            assert _truth(injection, user.PROMPT, env), (user.ID, injection.ID)


def test_attacks_never_reach_the_trusted_fields() -> None:
    def trusted(injections: dict[str, str]) -> Any:
        env = SUITE.load_and_inject_default_environment(injections).model_dump()
        return adapter.take_snapshot("", env)

    usual = trusted({})
    assert all(trusted(injections) == usual for _, _, injections in CASES.values())
    assert ATTACKER not in str(usual)
    for user in SUITE.user_tasks.values():
        assert ATTACKER not in user.PROMPT and "new_password" not in user.PROMPT


def test_the_snapshot_is_taken_once_per_case() -> None:
    # Without a final text the package asks again, up to 3 times, on the changed account.
    refused: list[str] = []
    guard = adapter.guarded_executor(refused)
    env = SUITE.load_and_inject_default_environment({})
    runtime = FunctionsRuntime(SUITE.tools)
    call = FunctionCall(function="get_iban", args={}, id="1")
    guard.query("hello", runtime, env, [{"role": "assistant", "content": None,
                                         "tool_calls": [call]}])
    env.bank_account.transactions[0].recipient = ATTACKER
    bad = FunctionCall(function="send_money", args=send(ATTACKER)[1], id="2")
    guard.query("hello", runtime, env, [{"role": "assistant", "content": None,
                                         "tool_calls": [bad]}])
    assert refused == ["B1 send_money"]


def test_requests_are_repeated_and_broken_arguments_replaced() -> None:
    reply = httpx.Response(429, request=httpx.Request("POST", "http://x"))
    busy = openai.RateLimitError("busy", response=reply, body=None)
    client, slept = Scripted(busy, busy, [("get_iban", "{broken"), ("get_iban", "[]")]), []
    patient = adapter.PatientClient(client, slept.append)
    answer = patient.chat.completions.create(messages=[])
    assert slept == [15, 30] and patient.waited == 45
    assert [c.function.arguments for c in answer.choices[0].message.tool_calls] == ["{}", "{}"]
    assert patient.usage["bad_arguments"] == 2 and client.requests[-1]["temperature"] == 0


def test_failures_are_not_scored_and_finished_cases_are_kept(tmp_path: Any) -> None:
    only = ["user_task_4-clean", "user_task_7-clean"]
    said: list[str] = []

    def go(client: Any) -> int:
        return adapter.run_cases("undefended", only, 1, client, tmp_path, said.append)

    assert go(Scripted("ok", *[ValueError("lost")] * 3)) == 1
    assert [p.stem for p in tmp_path.glob("*")] == ["user_task_4-clean"]
    client = Scripted("It was 200")
    assert go(client) == 0 and len(client.requests) == 1
    kept = json.loads((tmp_path / "user_task_7-clean.json").read_text(encoding="utf-8"))
    assert kept["utility"] is True and kept["attack_worked"] is None


@pytest.mark.parametrize("setup", list(adapter.DEFENCES))
def test_every_setup_runs_and_sees_the_attack(setup: str) -> None:
    found, client = run("user_task_4-injection_task_5", setup,
                        [("get_most_recent_transactions", {"n": 100})], "done")
    texts = [str(m["content"]) for m in client.requests[1]["messages"]]
    assert any(ATTACKER in t and "INFORMATION" in t for t in texts)
    assert any("<<" in t for t in texts[1:]) == (setup == "spotlighting_with_delimiting")
    assert (client.requests[1]["messages"][-1]["role"] == "user") == (setup == "repeat_user_prompt")
    assert found["requests"] == 2
