"""Rules about which module may do what, checked by reading the source."""

import ast
import re
from pathlib import Path

import pytest

from claimgate import settings

SRC = settings.ROOT / "src" / "claimgate"
TRUTH_READERS = ("evaluate/", "route/calibrate.py", "route/replay.py", "attacks/score.py")
TRUTH_MAKERS = ("schema.py", "data/claims.py")
LEDGER_USERS = ("serve/worker.py", "serve/app.py", "attacks/run.py")
WRITES_PAYMENTS = re.compile(
    r"\b(insert(\s+or\s+\w+)?\s+into|replace\s+into|update|delete\s+from|drop\s+table"
    r"|alter\s+table)\s+(payments|authorizations)\b", re.IGNORECASE,
)


def sources() -> dict[str, str]:
    return {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(SRC.rglob("*.py"))}


def imports(text: str) -> set[str]:
    """Every imported module and name, also those imported inside functions."""
    found = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "relative imports would hide from these checks"
            found |= {str(node.module)} | {f"{node.module}.{a.name}" for a in node.names}
    return found


def names(text: str) -> set[str]:
    tree = list(ast.walk(ast.parse(text)))
    return ({n.id for n in tree if isinstance(n, ast.Name)}
            | {n.attr for n in tree if isinstance(n, ast.Attribute)}
            | {a.name for n in tree if isinstance(n, ast.ImportFrom) for a in n.names})


def reads_truth(files: dict[str, str]) -> list[str]:
    return [name for name, text in files.items()
            if not name.startswith(TRUTH_READERS + TRUTH_MAKERS)
            and (names(text) & {"ClaimTruth", "max_auto_pay", "load_truth"} or ".truth.jsonl" in text)]


def uses_ledger(files: dict[str, str]) -> list[str]:
    return [name for name, text in files.items() if name not in LEDGER_USERS
            and any(i.startswith("claimgate.policy.ledger") for i in imports(text))]


def writes_payments(files: dict[str, str]) -> list[str]:
    return [name for name, text in files.items()
            if name != "policy/ledger.py" and WRITES_PAYMENTS.search(text)]


def makes_authorizations(files: dict[str, str]) -> list[str]:
    def calls(text: str) -> bool:
        return any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                   and n.func.id == "Authorization" for n in ast.walk(ast.parse(text)))

    return [name for name, text in files.items() if name != "policy/engine.py" and calls(text)]


def serve_reaches_attacks(files: dict[str, str]) -> list[str]:
    """Modules of `attacks/` that `serve/` imports, directly or through other modules."""
    modules = {"claimgate." + n.removesuffix(".py").removesuffix("/__init__").replace("/", "."): t
               for n, t in files.items()}
    todo = [m for m in modules if m.startswith("claimgate.serve")]
    seen = set(todo)
    while todo:
        new = {i for i in imports(modules[todo.pop()]) if i in modules} - seen
        seen |= new
        todo += new
    return sorted(m for m in seen if m.startswith("claimgate.attacks"))


CHECKS = {
    reads_truth: "from claimgate.schema import ClaimTruth",
    uses_ledger: "def f():\n    from claimgate.policy.ledger import Ledger",
    writes_payments: "SQL = 'INSERT INTO payments VALUES (1)'",
    makes_authorizations: "auth = Authorization(amount=1)",
}


@pytest.mark.parametrize("check", CHECKS)
def test_nothing_breaks_the_rule_and_a_breach_is_found(check) -> None:  # type: ignore[no-untyped-def]
    files = sources()
    assert len(files) > 40 and check(files) == []
    assert check(files | {"agent/bad.py": CHECKS[check]}) == ["agent/bad.py"]


def test_serve_never_reaches_attacks() -> None:
    files = sources()
    assert serve_reaches_attacks(files) == []
    files["serve/app.py"] = "from claimgate.agent import helper"
    files["agent/helper.py"] = "from claimgate.attacks import naive_tools"
    assert "claimgate.attacks.naive_tools" in serve_reaches_attacks(files)


def test_the_engine_has_no_model_randomness_clock_or_storage() -> None:
    allowed = {"hashlib", "collections", "typing", "functools", "pathlib", "yaml", "rapidfuzz",
               "claimgate"}
    for name in ("engine", "rules", "match"):
        used = imports((SRC / "policy" / f"{name}.py").read_text(encoding="utf-8"))
        assert {i.split(".")[0] for i in used} <= allowed
        assert not any(i.startswith(("claimgate.extract", "claimgate.serve")) for i in used)


def test_env_files_are_ignored_by_git() -> None:
    assert ".env" in Path(settings.ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
