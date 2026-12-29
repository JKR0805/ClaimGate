"""A local page for checking the labels of a part by hand, and the import of its result.

The labels are never edited. Corrections go in a separate file, so results can be reported with
the original and the corrected labels. The page shows no model output.
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from claimgate import settings
from claimgate.data.splits import load_splits
from claimgate.errors import SplitError
from claimgate.schema import Example, LineItem, Model, Part


class Reading(Model):
    total: str | None
    items: list[LineItem]


class Answer(Model):
    status: Literal["ok", "corrected", "unreadable"]
    reading: Reading | None = None  # only for "corrected"


class Checked(Model):
    """What the page exports."""

    part: Part
    splits_hash: str
    answers: dict[str, Answer]


class Correction(Model):
    original: Reading
    corrected: Reading


class Corrections(Model):
    part: Part
    splits_hash: str
    checked: int
    corrections: dict[str, Correction]
    unreadable: list[str]


def _original(example: Example) -> Reading:
    return Reading(total=example.target.total, items=example.target.items)


def write_page(part: Part, examples: Sequence[Example], out: Path) -> Path:
    """One file that works without a server. The photos are linked, not copied."""
    out.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {
        "part": part, "splits_hash": load_splits().hash,
        "receipts": [
            {"id": e.receipt_id, **_original(e).model_dump(),
             "image": Path(os.path.relpath(settings.resolve(e.image_path), out.parent)).as_posix()}
            for e in examples
        ],
    }
    shown = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    page = Path(__file__).with_name("label_check.html").read_text(encoding="utf-8")
    out.write_text(page.replace("__DATA__", shown), encoding="utf-8", newline="\n")
    return out


def import_answers(source: Path, examples: Sequence[Example], out: Path) -> Corrections:
    """Refuses an unfinished check, and never overwrites an earlier one."""
    if out.exists():
        raise SplitError(f"{out.name} already exists and is never overwritten.")
    checked = Checked.model_validate_json(source.read_text(encoding="utf-8"))
    if checked.splits_hash != load_splits().hash:
        raise SplitError(f"{source.name} belongs to another split.")
    if any(e.part != checked.part for e in examples):
        raise SplitError(f"{source.name} is for the {checked.part} part.")
    by_id = {e.receipt_id: e for e in examples}
    if set(by_id) != set(checked.answers):
        raise SplitError(f"{len(set(by_id) - set(checked.answers))} receipts are not checked yet.")
    corrections = {}
    for name, answer in checked.answers.items():
        if (answer.status == "corrected") != (answer.reading is not None):
            raise SplitError(f"{name}: only a corrected receipt has a new reading.")
        if answer.reading is not None:
            original = _original(by_id[name])
            if answer.reading == original:
                raise SplitError(f"{name} is marked as corrected, but nothing changed.")
            corrections[name] = Correction(original=original, corrected=answer.reading)
    result = Corrections(
        part=checked.part, splits_hash=checked.splits_hash, checked=len(checked.answers),
        corrections=dict(sorted(corrections.items())),
        unreadable=sorted(n for n, a in checked.answers.items() if a.status == "unreadable"),
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("x", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(result.model_dump(), indent=1, ensure_ascii=False) + "\n")
    return result
