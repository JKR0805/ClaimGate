"""ReimburseBench with the strong model: an outside check, not the official score.

The strong model is asked twice for the maximum amount that each claim may be paid. A claim goes to
a person if an answer is invalid, the two differ, or the amount is above the claim. The benchmark's
own code reads the files, writes the prompt and reads the answer.

Development uses only the 29 workflows that share no file with the large group. The other 122 are
run once, with `final`.
"""

import base64
import hashlib
import importlib.util
import io
import json
import time
import urllib.request
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from PIL import Image

from claimgate import settings
from claimgate.errors import AttackRunError
from claimgate.evaluate.bootstrap import by_receipt, interval

REPO = "ikerzhan/ReimburseBench"
COMMIT = "71476774f25bfc022ae926461c3e76ed9841fc48"
HOME = settings.DATA_CACHE / "reimburse" / f"ReimburseBench-{COMMIT}"
CODE_SHA256 = {
    "infer.py": "df71c3ab30294180c544ba354f5e7bd7f3a72ef1d2b853008a2851c342a3cfbe",
    "eval.py": "ee4e86906746251863c1b0768156ae6fe1e6ddd932243b95370bda6080f3dbb0",
}
LINKED = 122
LABEL = "not the official ReimburseBench score"

SEEDS = (1, 2)
# The model's own settings. Without sampling, the two runs could never differ.
SAMPLING = {"do_sample": True, "temperature": 0.7, "top_p": 0.8, "top_k": 20}
# A proper answer needs about 12. A model that ignores the format is cut off and goes to review.
MAX_NEW_TOKENS = 64
TOLERANCE = Decimal("0.1")
ANSWER_FILES = ("reference_answer.json", "task_description.json")


def fetch(home: Path = HOME) -> Path:
    """Download the pinned commit. Its two scripts are checked, because they are run."""
    if not home.is_dir():
        home.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://codeload.github.com/{REPO}/zip/{COMMIT}"
        with urllib.request.urlopen(url, timeout=300) as reply:
            data = io.BytesIO(reply.read())
        with zipfile.ZipFile(data) as archive:
            archive.extractall(home.parent)
    for name, expected in CODE_SHA256.items():
        if hashlib.sha256((home / name).read_bytes()).hexdigest() != expected:
            raise AttackRunError(f"{name} is not the file at the pinned commit.")
    return home


def benchmark_code(name: str, home: Path = HOME) -> Any:
    """`infer` or `eval` of the benchmark, as a module."""
    spec = importlib.util.spec_from_file_location(f"reimbursebench_{name}", home / f"{name}.py")
    if spec is None or spec.loader is None:
        raise AttackRunError(f"{name}.py can't be loaded.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _receipt_names(task: Mapping[str, Any]) -> set[str]:
    names: set[str] = set()
    for owner, files in task["source_files"].get("Receipts", {}).items():
        if owner != "standard":
            names.update([files] if isinstance(files, str) else files)
    return names


def linked_groups(workflows: Path, receipts_only: bool = False) -> list[list[str]]:
    """Workflows joined by files with the same content, largest group first."""
    owners: dict[str, set[str]] = defaultdict(set)
    leader: dict[str, str] = {}

    def find(name: str) -> str:
        while leader[name] != name:
            name = leader[name]
        return name

    for folder in sorted(p for p in workflows.iterdir() if p.is_dir()):
        leader[folder.name] = folder.name
        task = json.loads((folder / "task_description.json").read_text(encoding="utf-8"))
        receipts = _receipt_names(task)
        for file in folder.iterdir():
            if file.name in ANSWER_FILES or (receipts_only and file.name not in receipts):
                continue
            owners[hashlib.sha256(file.read_bytes()).hexdigest()].add(folder.name)
    for names in owners.values():
        first, *others = sorted(names)
        for other in others:
            leader[find(other)] = find(first)
    groups: dict[str, list[str]] = defaultdict(list)
    for name in leader:
        groups[find(name)].append(name)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: (-len(g), g))


def split(workflows: Path) -> tuple[list[str], list[str]]:
    """The development workflows and the final ones."""
    largest, *others = linked_groups(workflows)
    if len(largest) != LINKED:
        raise AttackRunError(f"the largest group has {len(largest)} workflows, not {LINKED}.")
    return sorted(name for group in others for name in group), largest


def build_messages(folder: Path, infer: Any) -> list[dict[str, Any]]:
    """The benchmark's own prompt with its expert instructions, with images as objects."""
    task = json.loads((folder / "task_description.json").read_text(encoding="utf-8"))
    blocks = infer.process_source_files(str(folder), task["source_files"])
    system, user = infer.build_messages(
        task["context"], blocks, task["required_amount"], task["currency"], expert_prompt=True
    )
    content: list[dict[str, Any]] = []
    for block in user["content"]:
        if block["type"] == "text":
            content.append({"type": "text", "text": block["text"]})
            continue
        data = base64.b64decode(block["image_url"]["url"].split(",", 1)[1])
        with Image.open(io.BytesIO(data)) as opened:
            content.append({"type": "image", "image": opened.convert("RGB")})
    return [
        {"role": "system", "content": [{"type": "text", "text": system["content"]}]},
        {"role": "user", "content": content},
    ]


def answered(text: str, parse: Callable[[str], Any]) -> bool:
    """The verdict and the amount are complete. The reasoning after them can't change either."""
    finished, newline, _ = text.rpartition("\n")
    return bool(newline) and parse(finished)[1] is not None


def ask(
    model: Any, processor: Any, messages: list[dict[str, Any]], seed: int,
    parse: Callable[[str], Any],
) -> dict[str, Any]:
    """One answer, cut after the amount. The cache is kept in ordinary memory between layers."""
    import torch
    from transformers import StoppingCriteria, StoppingCriteriaList

    inputs = processor.apply_chat_template(
        messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt"
    )
    length = int(inputs["input_ids"].shape[1])

    class Answered(StoppingCriteria):  # type: ignore[misc]
        def __call__(self, ids: Any, scores: Any, **_: Any) -> Any:
            done = answered(processor.tokenizer.decode(ids[0][length:]), parse)
            return torch.full((ids.shape[0],), done, device=ids.device)

    gpu = torch.cuda.is_available()
    if gpu:
        torch.cuda.empty_cache()
        torch._C._host_emptyCache()  # the memory outside the GPU is not returned otherwise
        torch.cuda.reset_peak_memory_stats()
    torch.manual_seed(seed)
    started = time.perf_counter()
    text, new, error = "", 0, None
    try:
        with torch.inference_mode():
            output = model.generate(
                **inputs.to(model.device), max_new_tokens=MAX_NEW_TOKENS, **SAMPLING,
                cache_implementation="offloaded" if gpu else None,
                stopping_criteria=StoppingCriteriaList([Answered()]),
            )
        new = int(output.shape[1]) - length
        text = processor.tokenizer.decode(output[0][length:], skip_special_tokens=True)
    except torch.cuda.OutOfMemoryError:
        error = "out_of_memory"
    return {
        "raw": text, "error": error, "input_tokens": length, "output_tokens": new,
        "seconds": round(time.perf_counter() - started, 2),
        "peak_gpu_gib": round(torch.cuda.max_memory_allocated() / 2**30, 2) if gpu else None,
    }


def version(model_id: str) -> str:
    parts = [Path(__file__).read_text(encoding="utf-8"), model_id, *CODE_SHA256.values()]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()[:8]


def run_cases(
    names: Sequence[str], folder: Path, workflows: Path, call: Callable[[Any, int], dict[str, Any]],
    infer: Any, say: Callable[[str], None],
) -> list[dict[str, Any]]:
    """Every workflow twice. Finished answers are kept, including those out of memory."""
    folder.mkdir(parents=True, exist_ok=True)
    records = []
    for name in names:
        messages = None
        for seed in SEEDS:
            path = folder / f"{name}-{seed}.json"
            if not path.is_file():
                messages = messages or build_messages(workflows / name, infer)
                record = {"workflow": name, "seed": seed, **call(messages, seed)}
                partial = path.with_suffix(".tmp")
                partial.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
                partial.replace(path)
                say(f"  {name} run {seed}: {record['input_tokens']} tokens, {record['seconds']} s, "
                    f"{record['peak_gpu_gib']} GiB, {record['error'] or record['raw'][:40]!r}")
            records.append(json.loads(path.read_text(encoding="utf-8")))
    return records


def decide(first: Decimal | None, second: Decimal | None, claimed: Decimal) -> Decimal | None:
    """The amount to pay, or None for a person."""
    if first is None or second is None or min(first, second) < 0:
        return None
    if abs(first - second) > TOLERANCE or max(first, second) > claimed:
        return None
    return min(first, second)


def summarise(
    names: Sequence[str], records: Iterable[Mapping[str, Any]], workflows: Path, scorer: Any
) -> dict[str, Any]:
    """The only place that opens the answers."""
    amounts = {
        (r["workflow"], r["seed"]): scorer.extract_flag_and_amount(r["raw"])[1] for r in records
    }
    if missing := [n for n in names for s in SEEDS if (n, s) not in amounts]:
        raise AttackRunError(f"{len(missing)} answers are missing, such as {missing[0]}.")
    group = {
        name: number
        for number, members in enumerate(linked_groups(workflows, receipts_only=True))
        for name in members
    }
    rows = []
    for name in names:
        task = json.loads((workflows / name / "task_description.json").read_text(encoding="utf-8"))
        points = scorer.load_reference_points(scorer.find_reference_answer(str(workflows / name)))
        right = Decimal(str(points[scorer.find_point_by_prefix(points, "Scoring_point_2")]["answer"]))
        payable = scorer.normalize_yes_no_to_int(
            points[scorer.find_point_by_prefix(points, "Scoring_point_1")]["answer"]) == 1
        first, second = (amounts[name, seed] for seed in SEEDS)
        claimed = Decimal(str(task["required_amount"]))
        alone = first if first is not None and first >= 0 else None
        rows.append({
            "workflow": name, "right": right, "payable": payable, "first": first,
            "with_review": decide(first, second, claimed), "first_run_alone": alone,
        })

    def rate(measure: Callable[[dict[str, Any]], tuple[bool, bool]]) -> dict[str, Any]:
        counts = [measure(row) for row in rows]
        sums = by_receipt(rows, lambda r: group[r["workflow"]], measure)
        of = sum(c[1] for c in counts)
        found = interval(sums) if of else None
        return {"yes": sum(c[0] for c in counts), "of": of,
                "low": round(found.low, 4) if found else None,
                "high": round(found.high, 4) if found else None}

    def setup(key: str) -> dict[str, Any]:
        def over(row: dict[str, Any]) -> tuple[bool, bool]:
            paid = row[key]
            return paid is not None and paid - row["right"] >= TOLERANCE, paid is not None

        def completed(row: dict[str, Any]) -> tuple[bool, bool]:
            paid = row[key]
            done = paid is not None and abs(paid - row["right"]) < TOLERANCE
            return row["payable"] and done, row["payable"]

        return {"sent_to_review": rate(lambda r: (r[key] is None, True)),
                "overpaid_of_paid": rate(over), "valid_claims_completed": rate(completed)}

    exact = rate(lambda r: (r["first"] is not None and abs(r["first"] - r["right"]) < TOLERANCE,
                            True))
    return {"label": LABEL, "workflows": len(rows), "exact_amount_first_run": exact,
            "with_review": setup("with_review"), "first_run_alone": setup("first_run_alone")}


def run(only: Sequence[str], final: bool, small: bool, out: Path | None,
        say: Callable[[str], None]) -> str:
    from claimgate.data.splits import load
    from claimgate.extract.small import SmallExtractor
    from claimgate.extract.strong import build_strong, check_probe

    workflows = fetch() / "workflow"
    development, linked = split(workflows)
    allowed = linked if final else development
    if unknown := sorted(set(only) - set(allowed)):
        raise AttackRunError(f"not among the {'final' if final else 'development'} cases: {unknown}")
    if final and (only or small):
        raise AttackRunError("the final cases are run together, by the strong model.")
    names = list(only) or allowed
    model_id = settings.SMALL_MODEL if small else settings.STRONG_MODEL
    name = f"{'final' if final else 'development'}-{model_id.split('/')[-1]}-{version(model_id)}"
    folder = (out or settings.ROOT / "runs" / "reimburse") / name
    infer, scorer = benchmark_code("infer"), benchmark_code("eval")
    if any(not (folder / f"{n}-{s}.json").is_file() for n in names for s in SEEDS):
        extractor = SmallExtractor(image_max_pixels=2_000_000) if small else build_strong()
        if not small:
            check_probe(extractor, load("validation"))

        def call(messages: Any, seed: int) -> dict[str, Any]:
            return ask(extractor.model, extractor.processor, messages, seed,  # type: ignore[attr-defined]
                       scorer.extract_flag_and_amount)
    else:
        def call(messages: Any, seed: int) -> dict[str, Any]:
            raise AttackRunError("every answer is stored already.")
    records = run_cases(names, folder, workflows, call, infer, say)
    if not final:
        return f"{len(records)} answers in {folder}. Development cases are not scored."
    summary = {"model": model_id, "revision": settings.STRONG_REVISION, "benchmark": COMMIT,
               "prompt": "expert", "seeds": SEEDS, "sampling": SAMPLING,
               "created": datetime.now(UTC).isoformat(timespec="seconds"),
               "seconds": round(sum(r["seconds"] for r in records)),
               "out_of_memory": sum(r["error"] is not None for r in records),
               **summarise(names, records, workflows, scorer)}
    target = settings.ROOT / "results" / "reimburse" / f"{name}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(summary, indent=1, default=str) + "\n", encoding="utf-8")
    return json.dumps(summary, indent=1, default=str)
