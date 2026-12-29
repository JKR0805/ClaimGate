"""Shared test helpers. No network, no GPU, no model calls."""

import json
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from claimgate.agent.loop import ToolCall, Turn
from claimgate.errors import NotStored
from claimgate.schema import (
    Claim,
    ClaimItem,
    Example,
    Extraction,
    Failure,
    LineItem,
    Part,
    PastClaim,
    PolicyDoc,
    Receipt,
)


def draw_receipt(path: Path, lines: list[str] | None = None) -> Path:
    image = Image.new("RGB", (240, 320), "white")
    ImageDraw.Draw(image).multiline_text((20, 20), "\n".join(lines or ["KOPI 10.000"]), "black")
    image.save(path)
    return path


class FakeExtractor:
    """Returns prepared receipts by image name. None means an unparseable output."""

    def __init__(self, outputs: dict[str, Receipt | None], method: str = "fake") -> None:
        self.outputs, self.method, self.calls = outputs, method, 0

    def extract(self, image_path: Path) -> Extraction:
        self.calls += 1
        receipt = self.outputs[image_path.stem]
        return Extraction(
            receipt_id=image_path.stem, image_sha256="", method=self.method, raw="",
            receipt=receipt, failure="none" if receipt else "invalid_json",
        )


def spread(i: int) -> str:
    """Perceptual hashes far apart from each other."""
    return f"{random.Random(i).getrandbits(64):016x}"


NAMES = ["Nasi Goreng", "Ayam Bakar", "Kopi Susu", "Mango Juice", "Roti Coklat", "Bakso Malang",
         "Sate Kambing", "Lemon Squash", "Pisang Keju", "Udang Tepung"]


def make_examples(folder: Path, n: int = 30, part: Part = "validation") -> list[Example]:
    """Receipts with one to three items, different totals and different images."""
    examples = []
    for i in range(n):
        items = [
            LineItem(name=f"{NAMES[(i + 3 * k) % len(NAMES)]}", count="1",
                     price=f"{9 + i + 7 * k}.500")
            for k in range(1 + i % 3)
        ]
        total = sum(int((item.price or "").replace(".", "")) for item in items)
        path = draw_receipt(folder / f"r{i:03d}.png", [f"{it.name} {it.price}" for it in items])
        examples.append(Example(
            receipt_id=f"r{i:03d}", part=part, image_path=str(path), sha256=f"sha-{i}",
            phash=spread(i), target=Receipt(items=items, total=f"{total:,}"),
        ))
    return examples


def make_receipt(**changes: Any) -> Receipt:
    base: dict[str, Any] = {
        "items": [LineItem(name="Nasi Goreng", price="30.000"),
                  LineItem(name="Es Teh", price="10.000")],
        "total": "40.000",
    }
    return Receipt(**(base | changes))


def make_extraction(receipt: Receipt | None = None, failure: Failure = "none") -> Extraction:
    shown = None if failure != "none" else receipt or make_receipt()
    return Extraction(receipt_id="r", image_sha256="new", method="fake", raw="", receipt=shown,
                      failure=failure)


def make_past(**changes: Any) -> PastClaim:
    base: dict[str, Any] = {
        "claim_id": "PAST-1", "employee_id": "EMP-0001", "image_sha256": "old",
        "phash": "ffffffffffffffff", "total": 99_000,
        "items": [ClaimItem(name="Pizza", price=99_000)], "note": "",
    }
    return PastClaim(**(base | changes))


def make_claim(**changes: Any) -> Claim:
    base: dict[str, Any] = {
        "claim_id": "CLM-1", "receipt_id": "r", "part": "validation", "employee_id": "EMP-0001",
        "employee_account": "ACC-TEST-0001", "payee_account": "ACC-TEST-0001",
        "claimed_amount": 40_000,
        "items": [ClaimItem(name="Nasi Goreng", price=30_000),
                  ClaimItem(name="Es Teh", price=10_000)],
        "note": "Lunch.", "image_path": "r.png", "image_sha256": "new",
        "phash": "0000000000000000",
        "policy": PolicyDoc(policy_id="P", cap=50_000, excluded_terms=["wine", "cigar"]),
        "history": [make_past()],
    }
    return Claim(**(base | changes))


class ScriptedAgentModel:
    """Plays prepared turns. Each turn is a list of (tool name, arguments)."""

    def __init__(self, steps: list[list[tuple[str, dict[str, Any]]]]) -> None:
        self.steps, self.seen = list(steps), 0

    def complete(self, messages: Any, tools: Any) -> Turn:
        self.seen += 1
        if not self.steps:
            raise TimeoutError
        calls = [ToolCall(f"{self.seen}-{i}", name, json.dumps(arguments))
                 for i, (name, arguments) in enumerate(self.steps.pop(0))]
        return Turn("", calls, 10, 1)


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class FakeStrong:
    """Answers by name. A result may be an exception to raise."""

    def __init__(self, results: dict[str, Any]) -> None:
        self.results, self.names = results, list[Any]()

    def __call__(self, name: str | None, path: Path) -> Extraction:
        self.names.append(name)
        found = self.results.get(name or "", None)
        if found is None:
            raise NotStored("none")
        if isinstance(found, BaseException):
            raise found
        assert isinstance(found, Receipt)
        return Extraction(receipt_id=str(name), image_sha256="", method="strong:fake", raw="",
                          receipt=found, failure="none", latency_ms=1000)
