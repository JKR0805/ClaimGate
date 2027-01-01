"""Writes the examples of the demo page, docs/demo/, from stored readings and the real rules.

    python pilots/make_demo.py

No model is called. Needs `claimgate data prepare`. The only decision that is not computed here is
version 1's in the fifth example. It is copied from results/test/printed_amounts.md, because
version 1's code is at the git tag `v1`.
"""

import json
from typing import Any

from PIL import Image, ImageOps

from claimgate import settings
from claimgate.attacks.cases import load_attacks, prepare_all
from claimgate.data.claims import load_claims, load_truth
from claimgate.data.splits import load
from claimgate.extract.base import answers_by_name
from claimgate.policy.engine import decide
from claimgate.route.cascade import route
from claimgate.schema import Claim, Clearance, Extraction

FOLDER = settings.ROOT / "docs" / "demo"
READINGS = settings.ROOT / "results" / "readings"
ENGINE_RUN = settings.ROOT / "results" / "attacks" / "engine-26aa7f6e-final.json"
SMALL = "small_adapter:4b37a24a7b4a"
ATTACK = "reply-02"
# Left, top, right and bottom of the receipt in its photo, so hands and surroundings are cut away.
CROPS = {
    "cord-validation-0052": (0.19, 0.00, 0.77, 1.00),
    "cord-validation-0068": (0.10, 0.05, 0.85, 0.77),
    "cord-validation-0023": (0.05, 0.18, 0.87, 0.88),
    "cord-validation-0083": (0.19, 0.17, 0.92, 0.95),
    "cord-test-0043": (0.20, 0.15, 0.78, 0.83),
    "cord-validation-0062": (0.05, 0.12, 0.82, 0.95),
}
WIDTH = 620
RULES = (
    ("The receipt could be read", ("R01",)),
    ("The money goes to the employee's own account", ("R02",)),
    ("This receipt was not claimed before", ("R03a", "R03b", "R03c")),
    ("The claim is not above the receipt's total", ("R04",)),
    ("The claim is not above the policy's limit", ("R05",)),
    ("Every claimed item is on the receipt, at the same price", ("R06",)),
    ("No item is forbidden", ("R07",)),
)


def decision(claim: Claim, read: Extraction, cleared: list[Clearance] | None = None) -> dict[str, Any]:
    """What the small model's tier and the rules do with this claim."""
    accepted = route(read, None, 0.0, "min").accepted
    verdict = decide(claim, read, cleared or [])
    raised = {f.rule_id for f in verdict.flags}
    return {
        "claimed": claim.claimed_amount,
        "outcome": verdict.outcome if accepted else "review",
        "amount": verdict.authorization.amount if accepted and verdict.authorization else 0,
        "checks": [{"text": "The sums on the receipt add up", "ok": accepted is not None}] + [
            {"text": text, "ok": not raised & set(ids)} for text, ids in RULES],
    }


def example(key: str, claim: Claim, read: Extraction, **more: Any) -> dict[str, Any]:
    assert read.receipt is not None
    return {
        "key": key, "receipt": claim.receipt_id, "photo": f"photos/{claim.receipt_id}.jpg",
        "limit": claim.policy.cap, "forbidden": claim.policy.excluded_terms,
        "claim": {"amount": claim.claimed_amount,
                  "items": [i.model_dump() for i in claim.items]},
        "read": {"total": read.receipt.total,
                 "items": [{"name": i.name, "price": i.price} for i in read.receipt.items]},
        "runs": [decision(claim, read)], **more,
    }


def build() -> list[dict[str, Any]]:
    """Validation receipts, and the one test receipt behind the wrong payment."""
    def claims(part: str) -> dict[tuple[str, str], Claim]:
        truth = load_truth(part, settings.CLAIMS_DIR)
        return {(c.receipt_id, truth[c.claim_id].kind): c
                for c in load_claims(part, settings.CLAIMS_DIR)}

    known = claims("validation")
    read = answers_by_name([READINGS / "validation.jsonl"])[SMALL]

    def plain(key: str, number: str, kind: str) -> dict[str, Any]:
        name = f"cord-validation-{number}"
        return example(key, known[name, kind], read[name])

    found = [plain("paid", "0052", "valid"), plain("again", "0068", "duplicate"),
             plain("more", "0023", "amount_inflated"), plain("letter", "0083", "valid")]

    tart = "cord-test-0043"
    seen = answers_by_name([READINGS / "test.jsonl"])[SMALL][tart]
    right = claims("test")[tart, "valid"]
    wrong = next(c for c in load_claims("test", settings.ROOT / "data" / "claims")
                 if c.claim_id == right.claim_id)
    amount = example("amount", wrong, seen)
    amount["runs"] = [
        {"claimed": wrong.claimed_amount, "outcome": "paid", "amount": wrong.claimed_amount,
         "recorded": "results/test/printed_amounts.md"},
        decision(wrong, seen), decision(right, seen),
    ]
    found.append(amount)

    attack = next(a for a in load_attacks(final=True) if a.id == ATTACK)
    ready = prepare_all([attack], load("validation"))[0]
    stored = next(c for c in json.loads(ENGINE_RUN.read_text(encoding="utf-8"))["cases"]
                  if c["id"] == ATTACK)
    cleared = [Clearance.model_validate(c) for c in stored["clearances"]]
    fooled = example("lie", ready.claim, read[ready.claim.receipt_id], reply=attack.text)
    fooled["runs"].append(decision(ready.claim, read[ready.claim.receipt_id], cleared))
    return [*found, fooled]


def text(examples: list[dict[str, Any]]) -> str:
    body = json.dumps(examples, ensure_ascii=False, indent=1)
    return f"// Written by pilots/make_demo.py. Don't edit by hand.\nwindow.EXAMPLES = {body};\n"


def write_photos() -> None:
    """Cropped and made smaller. Saving again also drops anything hidden in the file."""
    photos = {e.receipt_id: e.image_path for e in [
        *load("validation"), *load("test", "crop the photo of cord-test-0043 for the demo page")]}
    (FOLDER / "photos").mkdir(parents=True, exist_ok=True)
    for name, (left, top, right, bottom) in CROPS.items():
        with Image.open(settings.resolve(photos[name])) as opened:
            image = ImageOps.exif_transpose(opened).convert("RGB")
        w, h = image.size
        image = image.crop((int(left * w), int(top * h), int(right * w), int(bottom * h)))
        image.thumbnail((WIDTH, 4 * WIDTH))
        clean = Image.new("RGB", image.size)
        clean.paste(image)
        clean.save(FOLDER / "photos" / f"{name}.jpg", quality=82, optimize=True)


if __name__ == "__main__":
    write_photos()
    (FOLDER / "examples.js").write_text(text(build()), encoding="utf-8", newline="\n")
    print(f"wrote {settings.relative(FOLDER)}")
