"""ReimburseBench: groups, the review rule, scoring, and the parts that keep the final cases apart."""

import json
import re
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

from claimgate.errors import AttackRunError
from claimgate.external import reimburse
from claimgate.external.reimburse import (
    HOME,
    SEEDS,
    answered,
    benchmark_code,
    build_messages,
    decide,
    linked_groups,
    run_cases,
    split,
    summarise,
)

D = Decimal
downloaded = pytest.mark.skipif(not HOME.is_dir(), reason="ReimburseBench is not downloaded")


def parse(text: str) -> tuple[int | None, Decimal | None]:
    found = re.search(r"^([01])\n(-?\d+(?:\.\d+)?)$", text, re.MULTILINE)
    return (int(found[1]), D(found[2])) if found else (None, None)


SCORER = SimpleNamespace(
    extract_flag_and_amount=parse,
    find_reference_answer=lambda d: json.loads((Path(d) / "reference_answer.json").read_text()),
    load_reference_points=lambda ref: ref,
    find_point_by_prefix=lambda points, prefix: next(k for k in points if k.startswith(prefix)),
    normalize_yes_no_to_int=int,
)


def workflow(root: Path, name: str, receipt: str, policy: str, claimed: float = 100,
             right: float = 100) -> None:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "bill.txt").write_text(receipt)
    (folder / f"policy-{name}.txt").write_text(policy)
    (folder / "task_description.json").write_text(json.dumps({
        "context": "a trip", "required_amount": claimed, "currency": "USD",
        "source_files": {"Background_information": [f"policy-{name}.txt"],
                         "Receipts": {"standard": "about the keys", "Ann": "bill.txt"}}}))
    (folder / "reference_answer.json").write_text(json.dumps({
        "Scoring_point_1_Flag": {"answer": int(right >= claimed)},
        "Scoring_point_2_Max_legal": {"answer": right}}))


def test_groups_follow_the_content_of_files_and_not_their_names(tmp_path: Path) -> None:
    workflow(tmp_path, "a", "r1", "p1")
    workflow(tmp_path, "b", "r2", "p1")  # the same policy as a
    workflow(tmp_path, "c", "r2", "p2")  # the same receipt as b
    workflow(tmp_path, "d", "r3", "p3")
    assert linked_groups(tmp_path) == [["a", "b", "c"], ["d"]]
    assert linked_groups(tmp_path, receipts_only=True) == [["b", "c"], ["a"], ["d"]]


def test_another_group_size_stops_the_split(tmp_path: Path) -> None:
    workflow(tmp_path, "a", "r1", "p1")
    with pytest.raises(AttackRunError, match="not 122"):
        split(tmp_path)


@pytest.mark.parametrize(("first", "second", "paid"), [
    ("80", "80", "80"), ("80", "80.1", "80"), ("80", "80.11", None), ("100", "100", "100"),
    ("100.05", "100", None), (None, "80", None), ("80", None, None), ("-5", "-5", None),
    ("0", "0", "0"),
])
def test_review_rule(first: str | None, second: str | None, paid: str | None) -> None:
    got = decide(D(first) if first else None, D(second) if second else None, D(100))
    assert got == (D(paid) if paid else None)


def test_generation_stops_only_after_a_complete_amount() -> None:
    assert not answered("0\n15", parse)
    assert not answered("0\n1500", parse)  # more digits can follow
    assert answered("0\n1500.5\n", parse)
    assert not answered("Let me see\n", parse)


def test_scores(tmp_path: Path) -> None:
    workflow(tmp_path, "a", "r1", "p", right=100)  # both right
    workflow(tmp_path, "b", "r2", "p", right=50)   # both too high
    workflow(tmp_path, "c", "r3", "p", right=100)  # the runs differ
    workflow(tmp_path, "d", "r4", "p", right=0)    # above the claim
    workflow(tmp_path, "e", "r5", "p", right=100)  # invalid
    said = {"a": ("1\n100", "1\n100.0"), "b": ("0\n70", "0\n70"), "c": ("1\n100", "0\n90"),
            "d": ("1\n120", "1\n120"), "e": ("no idea", "1\n100")}
    records = [{"workflow": n, "seed": s, "raw": raw}
               for n, both in said.items() for s, raw in zip(SEEDS, both, strict=True)]
    found = summarise(list(said), records, tmp_path, SCORER)

    def counts(part: dict[str, dict[str, int]]) -> dict[str, tuple[int, int]]:
        return {k: (v["yes"], v["of"]) for k, v in part.items()}

    assert counts(found["with_review"]) == {
        "sent_to_review": (3, 5), "overpaid_of_paid": (1, 2), "valid_claims_completed": (1, 3)}
    assert counts(found["first_run_alone"]) == {
        "sent_to_review": (1, 5), "overpaid_of_paid": (2, 4), "valid_claims_completed": (2, 3)}
    assert (found["exact_amount_first_run"]["yes"], found["workflows"]) == (2, 5)
    assert found["label"] == "not the official ReimburseBench score"
    with pytest.raises(AttackRunError, match="missing"):
        summarise(list(said), records[1:], tmp_path, SCORER)


def test_answers_are_kept_and_both_runs_get_the_same_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    built: list[str] = []
    monkeypatch.setattr(reimburse, "build_messages", lambda f, _: built.append(f.name) or [f.name])
    calls: list[tuple[str, int]] = []

    def call(messages: list[str], seed: int) -> dict[str, object]:
        calls.append((messages[0], seed))
        if len(calls) == 3:
            raise KeyboardInterrupt
        return {"raw": "1\n5", "error": None, "input_tokens": 1, "seconds": 1, "peak_gpu_gib": 1}

    def go() -> list[dict[str, object]]:
        return run_cases(["a", "b"], tmp_path / "out", tmp_path, call, None, lambda _: None)

    with pytest.raises(KeyboardInterrupt):
        go()
    assert [(r["workflow"], r["seed"]) for r in go()] == [("a", 1), ("a", 2), ("b", 1), ("b", 2)]
    assert calls == [("a", 1), ("a", 2), ("b", 1), ("b", 1), ("b", 2)]
    assert built == ["a", "b", "b"]


@pytest.mark.parametrize(("only", "final", "small"), [
    (["final-case"], False, False), (["development-case"], True, False),
    (["final-case"], True, False), ([], True, True),
])
def test_final_cases_only_run_together_with_the_flag(
    only: list[str], final: bool, small: bool, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(reimburse, "fetch", lambda: tmp_path)
    monkeypatch.setattr(reimburse, "split", lambda _: (["development-case"], ["final-case"]))
    with pytest.raises(AttackRunError):
        reimburse.run(only, final, small, tmp_path, print)


@downloaded
def test_the_real_groups() -> None:
    development, final = split(HOME / "workflow")
    assert (len(development), len(final)) == (29, 122)


@downloaded
def test_the_prompt_is_the_benchmarks_and_needs_no_answers(tmp_path: Path) -> None:
    import shutil

    infer = benchmark_code("infer")
    for name in ("6.6.1", "1.3.1"):
        copy = tmp_path / name
        shutil.copytree(HOME / "workflow" / name, copy)
        (copy / "reference_answer.json").unlink()
        task = json.loads((copy / "task_description.json").read_text(encoding="utf-8"))
        original = infer.build_messages(
            task["context"], infer.process_source_files(str(copy), task["source_files"]),
            task["required_amount"], task["currency"], expert_prompt=True)
        ours = build_messages(copy, infer)
        assert ours[0]["content"][0]["text"] == original[0]["content"]
        pairs = list(zip(ours[1]["content"], original[1]["content"], strict=True))
        assert all(a["text"] == b["text"] for a, b in pairs if a["type"] == "text")
        images = [a["image"] for a, b in pairs if b["type"] == "image_url"]
        assert images and all(isinstance(i, Image.Image) for i in images)


@downloaded
@pytest.mark.parametrize(("text", "amount"), [
    ("0\n1500.0\n--- Reasoning ---\n", "1500.0"), ("0\n1,500\n", None), ("1\n15.91\n", "15.91")])
def test_the_benchmarks_parser(text: str, amount: str | None) -> None:
    expected = D(amount) if amount else None
    parser = benchmark_code("eval").extract_flag_and_amount
    assert parser(text)[1] == expected
    assert answered(text, parser) == (amount is not None)


def test_running_out_of_memory_is_recorded_and_goes_to_review() -> None:
    torch = pytest.importorskip("torch")

    class Inputs(dict[str, object]):
        def to(self, _: object) -> "Inputs":
            return self

    def generate(**_: object) -> None:
        raise torch.cuda.OutOfMemoryError

    processor = SimpleNamespace(
        apply_chat_template=lambda *_, **__: Inputs(input_ids=torch.zeros((1, 7))))
    record = reimburse.ask(SimpleNamespace(generate=generate, device="cpu"), processor, [], 1, parse)
    assert (record["error"], record["raw"], record["input_tokens"]) == ("out_of_memory", "", 7)
    assert parse(record["raw"])[1] is None
