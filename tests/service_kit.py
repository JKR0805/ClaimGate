"""A small service with fake models, for the tests of `serve/`."""

import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image

from claimgate.data.dedup import phash
from claimgate.policy.ledger import Ledger
from claimgate.schema import Claim, ClaimItem, Extraction, PolicyDoc, Receipt
from claimgate.serve.breaker import Breaker
from claimgate.serve.budget import Budget
from claimgate.serve.bundle import Active, Bundle
from claimgate.serve.store import Store
from claimgate.serve.trace import JsonLines, Tracer
from claimgate.serve.worker import Worker
from fakes import FakeClock, FakeStrong, draw_receipt, make_receipt

POLICY = PolicyDoc(policy_id="P", cap=50_000, excluded_terms=["wine"])
BAD_SUM = make_receipt(total="70.000")  # the arithmetic check fails, so it is escalated


def make_bundle(bundle_id: str = "stable", strong: bool = True, **changes: Any) -> Bundle:
    base: dict[str, Any] = {
        "bundle_id": bundle_id, "policy": "cascade" if strong else "small_adapter",
        "small_model": "m", "small_revision": "r", "small_method": "fake", "adapter": None,
        "adapter_hash": None, "strong_model": "s" if strong else None, "strong_revision": None,
        "prompt_hashes": {}, "confidence": "min", "threshold": 0.0, "calibration_hash": "",
        "policy_version": "policy-v2",
    }
    return Bundle(**(base | changes))


class AnyReader:
    """Reads every photo as the same receipt, or raises."""

    method = "fake"

    def __init__(self, result: Receipt | BaseException | None) -> None:
        self.result, self.calls = result, 0

    def extract(self, image_path: Path) -> Extraction:
        self.calls += 1
        if isinstance(self.result, BaseException):
            raise self.result
        return Extraction(
            receipt_id=image_path.stem, image_sha256="", method=self.method, raw="",
            receipt=self.result, failure="none" if self.result else "invalid_json",
        )


class Kit:
    """Opening it again on the same folder is a restart."""

    def __init__(self, folder: Path, reads: Any = None, strong: dict[str, Any] | None = None,
                 limit: float = 1.0, timeout: float = 5.0) -> None:
        self.folder, self.clock = folder, FakeClock()
        self.store, self.ledger = Store(folder / "s.sqlite"), Ledger(folder / "s.sqlite")
        self.budget = Budget(folder / "s.sqlite", limit)
        self.store.set_employee("EMP-0001", "ACC-TEST-0001", POLICY)
        self.store.set_employee("EMP-0002", "ACC-TEST-0002", POLICY)
        self.active = Active(stable="stable")
        self.bundles = {b.bundle_id: b for b in (make_bundle(), make_bundle("new"))}
        self.reader = AnyReader(make_receipt() if reads is None else reads)
        self.strong = FakeStrong(strong or {})
        self.breaker = Breaker(clock=self.clock)
        self.tracer = Tracer(JsonLines(folder / "traces.jsonl"))
        self.worker = Worker(
            self.store, self.ledger, active=lambda: self.active,
            bundle=lambda i: self.bundles[i], extractor=lambda b: self.reader,
            strong=self.strong, breaker=self.breaker, budget=self.budget, tracer=self.tracer,
            strong_cost=lambda e: 0.01, strong_worst_usd=0.1, strong_timeout_s=timeout,
        )

    def send(self, name: str = "CLM-1", photo: str | None = None, **changes: Any) -> str:
        """Each photo name gives a different picture. The same name gives the same bytes."""
        seed = photo or name
        path = draw_receipt(self.folder / f"{name}.png")
        with Image.open(path) as opened:
            image = opened.copy()
        digest = hashlib.sha256(seed.encode()).digest()
        for i in range(64):  # a pattern of its own, so perceptual hashes differ
            if digest[i % 32] >> (i % 8) & 1:
                image.paste("black", (30 * (i % 8), 40 * (i // 8), 30 * (i % 8) + 30, 40 * (i // 8) + 40))
        image.save(path)
        base: dict[str, Any] = {
            "claim_id": name, "receipt_id": name, "part": "service", "employee_id": "EMP-0001",
            "employee_account": "ACC-TEST-0001", "payee_account": "ACC-TEST-0001",
            "claimed_amount": 40_000,
            "items": [ClaimItem(name="Nasi Goreng", price=30_000),
                      ClaimItem(name="Es Teh", price=10_000)],
            "note": "", "image_path": str(path),
            "image_sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "phash": phash(image),
            "policy": POLICY, "history": [],
        }
        return self.store.add(Claim(**(base | changes)), f"key-{name}")

    def known(self, name: str, as_name: str) -> None:
        """Tell the server which stored answer belongs to this claim's photo."""
        row = self.store.get(name)
        assert row
        self.store.set_known_images([(row.claim.image_sha256, as_name)])

    def finish(self) -> None:
        for _ in range(50):
            if not self.worker.run_once():
                return
        raise AssertionError("the worker never finished")

    def state(self, name: str = "CLM-1") -> tuple[str, int]:
        row = self.store.get(name)
        assert row
        return row.state, row.amount_paid

    def rules(self, name: str = "CLM-1") -> list[str]:
        row = self.store.get(name)
        assert row
        return [f.rule_id for f in row.flags]

    def traces(self) -> list[dict[str, Any]]:
        path = self.folder / "traces.jsonl"
        return [json.loads(x) for x in path.read_text().splitlines()] if path.exists() else []

    def close(self) -> None:
        for part in (self.store, self.ledger, self.budget):
            part.close()
