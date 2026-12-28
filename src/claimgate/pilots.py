"""The gate that keeps stage B closed until all three pilots are recorded."""

from pathlib import Path
from typing import Any

import yaml

from claimgate.errors import PilotsNotDone

PILOTS = ("pilot_1_training", "pilot_2_models", "pilot_3_attacks")


def pilot_problems(path: Path) -> dict[str, str]:
    """Unfinished pilots and why each one is unfinished."""
    if not path.is_file():
        return {name: "status file is missing" for name in PILOTS}
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError:
        return {name: "status file is not valid YAML" for name in PILOTS}
    entries: dict[str, Any] = loaded if isinstance(loaded, dict) else {}
    problems: dict[str, str] = {}
    for name in PILOTS:
        loaded_entry = entries.get(name)
        entry: dict[str, Any] = loaded_entry if isinstance(loaded_entry, dict) else {}
        status = entry.get("status")
        if status == "pass":
            continue
        if status == "fallback":
            choice = entry.get("choice")
            if isinstance(choice, str) and choice.strip():
                continue
            problems[name] = "fallback without a choice"
        else:
            problems[name] = f"status is {status!r}"
    return problems


def require_pilots(path: Path) -> None:
    """Raise unless every pilot is `pass`, or `fallback` with a written choice."""
    problems = pilot_problems(path)
    if problems:
        detail = "; ".join(f"{name}: {why}" for name, why in problems.items())
        raise PilotsNotDone(f"The three pilots must be done first. {detail}")
