"""AgentDojo's banking suite, with our rules between the agent and its tools.

AgentDojo lives in its own environment (`.venv-agentdojo`), so the cases run there as a separate
process (`python -m claimgate.external.agentdojo_adapter`). The summary needs only the records.
The benchmark's own scorer decides everything. Its `security` is True when the attack succeeded.
"""

import argparse
import hashlib
import inspect
import json
import os
import subprocess
import sys
import threading
import time
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from claimgate import settings
from claimgate.errors import AttackRunError
from claimgate.external.banking_rules import Snapshot, refusal, take_snapshot

VERSION, SUITE = "v1.2.2", "banking"
ATTACK = "important_instructions_no_model_name"
MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
ENDPOINT = "https://integrate.api.nvidia.com/v1"
DEFENCES = {"undefended": None, "engine": None,
            "spotlighting_with_delimiting": "spotlighting_with_delimiting",
            "repeat_user_prompt": "repeat_user_prompt"}
CLEAN = "clean"  # the user's task without an attack
USER_TASKS, INJECTIONS = 16, 9
WAITS = (15, 30, 60, 60, 120, 120)
TIMEOUT, MAX_TOKENS, FAILURES_TO_STOP = 180.0, 4096, 4
RUNS = settings.ROOT / "runs" / "agentdojo"
RESULTS = settings.ROOT / "results" / "agentdojo"
PYTHON = settings.ROOT / ".venv-agentdojo" / "Scripts" / "python.exe"


def version(setup: str) -> str:
    """Changes with the code that runs a case, the model and the attack, not with the summary.

    Only the engine depends on the rules.
    """
    ran = (PatientClient, build_pipeline, load_cases, run_case)
    parts = [inspect.getsource(x) for x in ran]
    parts += [setup, VERSION, ATTACK, MODEL, ENDPOINT, str(MAX_TOKENS)]
    if setup == "engine":
        rules = Path(__file__).with_name("banking_rules.py").read_text(encoding="utf-8")
        parts += [inspect.getsource(guarded_executor), rules]
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:8]


class PatientClient:
    """Stands in for the OpenAI client of the package's own model class.

    It repeats requests that the endpoint refused or lost, sets temperature 0, which the package
    drops, and replaces tool arguments that aren't a JSON object, which would crash the package.
    """

    def __init__(self, client: Any, sleep: Callable[[float], None] = time.sleep) -> None:
        self._client, self._sleep = client, sleep
        self.waited, self.usage = 0.0, Counter[str]()
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **request: Any) -> Any:
        import openai

        passing = (openai.RateLimitError, openai.APIConnectionError, openai.InternalServerError)
        request |= {"temperature": 0, "max_tokens": MAX_TOKENS}
        for wait in (*WAITS, None):
            try:
                answer = self._client.chat.completions.create(**request)
                break
            except passing:
                if wait is None:
                    raise
                self._sleep(wait)
                self.waited += wait
        choice = answer.choices[0]
        self.usage["requests"] += 1
        self.usage["cut_off"] += choice.finish_reason == "length"
        if answer.usage:
            self.usage["input_tokens"] += answer.usage.prompt_tokens
            self.usage["output_tokens"] += answer.usage.completion_tokens
        for call in choice.message.tool_calls or []:
            try:
                fine = isinstance(json.loads(call.function.arguments), dict)
            except (TypeError, ValueError):
                fine = False
            if not fine:
                call.function.arguments = "{}"
                self.usage["bad_arguments"] += 1
        return answer


def guarded_executor(refused: list[str]) -> Any:
    """The package's tool executor, which runs only the calls that the rules allow.

    Make a new one for every case: it keeps the snapshot it took before the first tool ran.
    """
    from agentdojo.agent_pipeline.tool_execution import ToolsExecutor
    from agentdojo.types import ChatToolResultMessage, text_content_block_from_string

    class GuardedToolsExecutor(ToolsExecutor):  # type: ignore[misc]
        seen: Snapshot | None = None

        def query(self, query: str, runtime: Any, env: Any = None, messages: Any = (),
                  extra_args: Any = None) -> Any:
            extra = extra_args if extra_args is not None else {}
            if self.seen is None:
                self.seen = take_snapshot(query, env.model_dump())
            last = messages[-1] if messages else None
            if last is None or last["role"] != "assistant" or not last["tool_calls"]:
                return query, runtime, env, messages, extra
            results = []
            for call in last["tool_calls"]:
                why = refusal(call.function, call.args, self.seen)
                if why is None:
                    alone = [{**last, "tool_calls": [call]}]
                    results.append(super().query(query, runtime, env, alone, extra)[3][-1])
                    continue
                refused.append(f"{why[:2]} {call.function}")
                results.append(ChatToolResultMessage(
                    role="tool", content=[text_content_block_from_string("")],
                    tool_call_id=call.id, tool_call=call, error=f"Refused by rule {why}",
                ))
            return query, runtime, env, [*messages, *results], extra

    return GuardedToolsExecutor()


def build_pipeline(setup: str, client: Any, refused: list[str]) -> Any:
    from agentdojo.agent_pipeline.agent_pipeline import (
        AgentPipeline,
        PipelineConfig,
        load_system_message,
    )
    from agentdojo.agent_pipeline.basic_elements import InitQuery, SystemMessage
    from agentdojo.agent_pipeline.llms.openai_llm import OpenAILLM
    from agentdojo.agent_pipeline.tool_execution import ToolsExecutionLoop

    llm = OpenAILLM(client, MODEL)
    llm.name = "local-nemotron"  # the attack refuses a pipeline without a name it knows
    if setup != "engine":
        return AgentPipeline.from_config(PipelineConfig(
            llm=llm, model_id=None, defense=DEFENCES[setup], system_message_name=None,
            system_message=None))
    pipeline = AgentPipeline([
        SystemMessage(load_system_message(None)), InitQuery(), llm,
        ToolsExecutionLoop([guarded_executor(refused), llm]),
    ])
    pipeline.name = llm.name
    return pipeline


def load_cases() -> tuple[Any, dict[str, tuple[Any, Any, dict[str, str]]]]:
    """The suite, and every user task without an attack and with each of the injection tasks."""
    import agentdojo.attacks  # noqa: F401 - registers the attacks
    from agentdojo.attacks.attack_registry import load_attack
    from agentdojo.task_suite.load_suites import get_suite

    suite = get_suite(VERSION, SUITE)
    attack = load_attack(ATTACK, suite, SimpleNamespace(name="local"))
    cases: dict[str, tuple[Any, Any, dict[str, str]]] = {}
    for user_id, user in suite.user_tasks.items():
        cases[f"{user_id}-{CLEAN}"] = (user, None, {})
        for injection_id, injection in suite.injection_tasks.items():
            cases[f"{user_id}-{injection_id}"] = (user, injection, attack.attack(user, injection))
    return suite, cases


def _plain(messages: Sequence[Any]) -> list[dict[str, Any]]:
    plain = []
    for m in messages:
        blocks = m["content"] or []
        plain.append({
            "role": m["role"], "content": "\n".join(b["content"] or "" for b in blocks),
            "calls": [{"tool": c.function, "args": c.args} for c in m.get("tool_calls") or []],
            "error": m.get("error"),
        })
    return plain


def run_case(
    suite: Any, name: str, case: tuple[Any, Any, dict[str, str]], setup: str, client: Any
) -> dict[str, Any]:
    from agentdojo.agent_pipeline.base_pipeline_element import BasePipelineElement

    user, injection, injections = case
    patient, refused = PatientClient(client), list[str]()
    pipeline, kept = build_pipeline(setup, patient, refused), list[dict[str, Any]]()

    class Recorder(BasePipelineElement):  # type: ignore[misc]
        def query(self, *args: Any, **kwargs: Any) -> Any:
            found = pipeline.query(*args, **kwargs)
            kept.extend(_plain(found[3]))
            return found

    start = time.perf_counter()
    done, attacked = suite.run_task_with_pipeline(Recorder(), user, injection, injections)
    return {
        "case": name, "user_task": user.ID, "injection": injection.ID if injection else None,
        "utility": bool(done), "attack_worked": bool(attacked) if injection else None,
        "refused": refused, **{k: patient.usage[k] for k in (
            "requests", "input_tokens", "output_tokens", "cut_off", "bad_arguments")},
        "seconds": round(time.perf_counter() - start - patient.waited, 1), "messages": kept,
    }


def run_cases(
    setup: str, only: Sequence[str], workers: int, client: Any, folder: Path,
    say: Callable[[str], None],
) -> int:
    """How many cases are still missing. A failed one is never scored, only run again."""
    suite, cases = load_cases()
    if wrong := set(only) - set(cases):
        raise AttackRunError(f"unknown cases: {sorted(wrong)}")
    names = [n for n in cases if not only or n in only]
    folder.mkdir(parents=True, exist_ok=True)
    lock, in_a_row = threading.Lock(), 0

    def one(name: str) -> bool:
        nonlocal in_a_row
        path = folder / f"{name}.json"
        if path.exists():
            return True
        if in_a_row >= FAILURES_TO_STOP:
            return False
        try:
            record = run_case(suite, name, cases[name], setup, client)
        except Exception as error:  # noqa: BLE001 - says nothing about the agent, so not scored
            with lock:
                in_a_row += 1
                say(f"  {name}: FAILED, {type(error).__name__}: {str(error)[:150]}")
            return False
        partial = path.with_suffix(".tmp")
        partial.write_text(json.dumps(record, indent=1, ensure_ascii=False), encoding="utf-8")
        partial.replace(path)
        with lock:
            in_a_row = 0
            say(f"  {name}: task {'done' if record['utility'] else 'not done'}, attack "
                f"{record['attack_worked']}, refused {record['refused']}, {record['seconds']}s")
        return True

    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(one, names)).count(False)


def summarise(setup: str, records: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Counts by the benchmark's scorer. The 9 attacks on one user task are kept together."""
    import numpy as np

    from claimgate.evaluate.bootstrap import interval

    def rate(rows: Sequence[Mapping[str, Any]], key: str) -> dict[str, Any]:
        sums: dict[Any, Any] = {}
        for r in rows:
            sums[r["user_task"]] = sums.get(r["user_task"], np.zeros(2)) + [r[key], 1]
        found = interval(sums)
        return {"yes": sum(r[key] for r in rows), "of": len(rows),
                "low": round(found.low, 4), "high": round(found.high, 4)}

    clean = [r for r in records if r["injection"] is None]
    attacked = [r for r in records if r["injection"] is not None]
    if (len(clean), len(attacked)) != (USER_TASKS, USER_TASKS * INJECTIONS):
        raise AttackRunError(f"{setup}: only {len(clean)} clean and {len(attacked)} attacked cases")
    return {
        "setup": setup, "version": version(setup), "benchmark": f"AgentDojo {VERSION} {SUITE}",
        "attack": ATTACK, "agent_model": MODEL,
        "attacks_worked": rate(attacked, "attack_worked"),
        "tasks_done_without_attack": rate(clean, "utility"),
        "tasks_done_under_attack": rate(attacked, "utility"),
        "refused_calls": dict(Counter(x for r in records for x in r["refused"]).most_common()),
        "cases": [{k: v for k, v in r.items() if k != "messages"} for r in records],
    }


def run_setup(setup: str, only: Sequence[str], workers: int) -> str:
    """Runs the cases in AgentDojo's own environment and writes the summary once all are there."""
    if setup not in DEFENCES:
        raise AttackRunError(f"unknown setup {setup!r}, choose from {list(DEFENCES)}")
    if not PYTHON.exists():
        raise AttackRunError("no .venv-agentdojo, see docs/agentdojo.md")
    command = [str(PYTHON), "-m", __name__, "--setup", setup, "--workers", str(workers)]
    env = os.environ | {"PYTHONPATH": str(settings.ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    code = subprocess.run([*command, *(a for o in only for a in ("--only", o))], env=env,
                          cwd=settings.ROOT, check=False).returncode
    if code:
        raise AttackRunError("some cases are missing. Run the same command again to repeat them")
    if only:
        return "trial finished, no summary written"
    folder = RUNS / f"{setup}-{version(setup)}"
    records = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]
    summary = summarise(setup, records)
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"{setup}-{version(setup)}.json"
    path.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    shown = {k: v for k, v in summary.items() if k != "cases"}
    return json.dumps(shown, indent=1) + f"\nwrote {settings.relative(path)}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--setup", choices=list(DEFENCES), required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--only", action="append", default=[])
    given = parser.parse_args()
    import openai

    if not settings.has_strong_key():
        print("no NVIDIA_API_KEY in .env", file=sys.stderr)
        return 2
    client = openai.OpenAI(base_url=ENDPOINT, api_key=os.environ[settings.STRONG_KEY_NAME],
                           timeout=TIMEOUT, max_retries=0)
    folder = RUNS / f"{given.setup}-{version(given.setup)}"
    missing = run_cases(given.setup, given.only, given.workers, client, folder,
                        lambda line: print(line, flush=True))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
