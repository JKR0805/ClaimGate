"""The claims of a part, made once from its labels and once from its hand-corrected labels.

Other labels change the generator's random draws. So a claim of the second set can have the same
ID as one of the first, but another photo. Everything that belongs to a photo is kept apart.
"""

from collections.abc import Sequence
from pathlib import Path

from claimgate import settings
from claimgate.data.claims import generate
from claimgate.data.label_check import Corrections, Reading
from claimgate.data.splits import load_splits
from claimgate.errors import SplitError
from claimgate.extract.base import ImageRef
from claimgate.schema import Claim, Example, Part


def corrections_path(part: Part) -> Path:
    return settings.ROOT / "data" / f"{part}_corrections.json"


def corrected_examples(part: Part, examples: Sequence[Example]) -> list[Example] | None:
    """Copies with the corrected totals and items, or None if the part was never checked."""
    path = corrections_path(part)
    if not path.is_file():
        return None
    found = Corrections.model_validate_json(path.read_text(encoding="utf-8"))
    if found.part != part or found.splits_hash != load_splits().hash:
        raise SplitError(f"{path.name} belongs to another part or split.")
    if missing := set(found.corrections) - {e.receipt_id for e in examples}:
        raise SplitError(f"{path.name} corrects unknown receipts: {', '.join(sorted(missing))}")
    changed = []
    for example in examples:
        fix = found.corrections.get(example.receipt_id)
        if fix is not None:
            label = Reading(total=example.target.total, items=example.target.items)
            if label != fix.original:
                raise SplitError(f"{example.receipt_id}: the label is not the one that was checked.")
            target = example.target.model_copy(
                update={"total": fix.corrected.total, "items": fix.corrected.items})
            example = example.model_copy(update={"target": target})
        changed.append(example)
    return changed


def label_sets(part: Part, examples: Sequence[Example]) -> dict[str, list[Example]]:
    """The receipts by the name of their set: the part's own, and `<part>_corrected`."""
    sets = {str(part): list(examples)}
    if (corrected := corrected_examples(part, examples)) is not None:
        sets[f"{part}_corrected"] = corrected
    return sets


def photo_folder(name: str) -> Path:
    suffix = "_corrected" if name.endswith("_corrected") else ""
    return settings.DATA_CACHE / f"rephoto{suffix}"


def new_photos(name: str, examples: Sequence[Example]) -> list[ImageRef]:
    """Makes the claims of a set, and so their new photos, each stored under its claim's ID."""
    claims: list[Claim] = [c for c, _ in generate(examples, 0, image_dir=photo_folder(name))]
    return [ImageRef(c.claim_id, c.image_path, c.image_sha256)
            for c in claims if Path(c.image_path).stem == c.claim_id]
