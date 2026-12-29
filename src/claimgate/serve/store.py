"""The service's own records in SQLite: claims and their states, employees and past claims.

Payments are not here. Only the ledger knows what was paid, and where the two differ, the
ledger is right.
"""

import json
import sqlite3
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Annotated, Any, Literal

from pydantic import Field

from claimgate.errors import ServiceError
from claimgate.normalize.money import normalize_money
from claimgate.policy.match import read_items
from claimgate.schema import Claim, ClaimItem, Extraction, Flag, Model, PastClaim, PolicyDoc

State = Literal["received", "extracting", "deciding", "paid", "rejected", "review"]
UNFINISHED = ("received", "extracting", "deciding")
DecidedBy = Literal["engine", "human", "service"]
Amount = Annotated[int, Field(strict=True, gt=0, le=10**12)]
Text = Annotated[str, Field(min_length=1, max_length=200)]

_SCHEMA = """
CREATE TABLE IF NOT EXISTS employees (
    employee_id TEXT PRIMARY KEY, account TEXT NOT NULL, policy TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS past_claims (claim_id TEXT PRIMARY KEY, body TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS known_images (sha256 TEXT PRIMARY KEY, name TEXT NOT NULL) STRICT;
CREATE TABLE IF NOT EXISTS claims (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL UNIQUE,
    claim TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'received' CHECK (state IN
        ('received', 'extracting', 'deciding', 'paid', 'rejected', 'review')),
    attempts INTEGER NOT NULL DEFAULT 0,
    bundle_id TEXT,
    routed TEXT,
    flags TEXT NOT NULL DEFAULT '[]',
    amount_paid INTEGER NOT NULL DEFAULT 0,
    decided_by TEXT
) STRICT;
CREATE TABLE IF NOT EXISTS human_decisions (
    number INTEGER PRIMARY KEY, at TEXT NOT NULL, claim_id TEXT NOT NULL,
    reviewer_id TEXT NOT NULL, action TEXT NOT NULL, amount INTEGER) STRICT;
CREATE TABLE IF NOT EXISTS shadow_results (
    claim_id TEXT NOT NULL, bundle_id TEXT NOT NULL, outcome TEXT NOT NULL,
    amount INTEGER NOT NULL, PRIMARY KEY (claim_id, bundle_id)) STRICT;
"""


class RequestItem(Model):
    name: Text
    price: Annotated[int, Field(strict=True, ge=-(10**12), le=10**12)]


class ClaimRequest(Model):
    """All that a claimant may say. The account, policy and history come from this database."""

    employee_id: Text
    payee_account: Text
    claimed_amount: Amount
    items: Annotated[list[RequestItem], Field(min_length=1, max_length=100)]
    note: Annotated[str, Field(max_length=2000)] = ""


class Routed(Model):
    """What reading the receipt gave. Saved before deciding, so a restart doesn't read again."""

    accepted: Extraction | None
    reason: str
    score: float
    calls: list[Extraction]


class ClaimRow(Model):
    number: int
    claim_id: str
    state: State
    attempts: int
    bundle_id: str | None
    routed: Routed | None
    flags: list[Flag]
    amount_paid: int
    decided_by: DecidedBy | None
    claim: Claim  # without its history


_COLUMNS = ("number", "claim_id", "state", "attempts", "bundle_id", "routed", "flags",
            "amount_paid", "decided_by", "claim")


def _as_past(row: ClaimRow) -> PastClaim:
    """An earlier claim as history, with what was read from its receipt if that is known."""
    claim, total, items = row.claim, row.claim.claimed_amount, row.claim.items
    calls = row.routed.calls if row.routed else []
    accepted = row.routed.accepted if row.routed else None
    for found in [accepted, *reversed(calls)]:
        read = normalize_money(found.receipt.total) if found and found.receipt else None
        if found and found.receipt and read is not None:
            total = read
            items = [ClaimItem(name=i.name, price=i.price) for i in read_items(found.receipt)
                     if i.price is not None]
            break
    return PastClaim(
        claim_id=claim.claim_id, employee_id=claim.employee_id, image_sha256=claim.image_sha256,
        phash=claim.phash, total=total, items=items, note=claim.note,
    )


class Store:
    def __init__(self, path: Path | str) -> None:
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        self._db.executescript(_SCHEMA)

    def close(self) -> None:
        self._db.close()

    def _run(self, sql: str, values: Sequence[Any] = ()) -> list[Any]:
        with self._lock:
            return self._db.execute(sql, values).fetchall()

    # What the service knows by itself

    def set_employee(self, employee_id: str, account: str, policy: PolicyDoc) -> None:
        self._run("INSERT OR REPLACE INTO employees VALUES (?, ?, ?)",
                  (employee_id, account, policy.model_dump_json()))

    def employee(self, employee_id: str) -> tuple[str, PolicyDoc] | None:
        rows = self._run("SELECT account, policy FROM employees WHERE employee_id = ?",
                         (employee_id,))
        return (rows[0][0], PolicyDoc.model_validate_json(rows[0][1])) if rows else None

    def add_past(self, claim: PastClaim) -> None:
        self._run("INSERT OR REPLACE INTO past_claims VALUES (?, ?)",
                  (claim.claim_id, claim.model_dump_json()))

    def set_known_images(self, names: Iterable[tuple[str, str]]) -> None:
        """(hash, name) of images whose stored answers may be used."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            self._db.execute("DELETE FROM known_images")
            self._db.executemany("INSERT OR IGNORE INTO known_images VALUES (?, ?)", names)
            self._db.execute("COMMIT")

    def known_name(self, sha256: str) -> str | None:
        rows = self._run("SELECT name FROM known_images WHERE sha256 = ?", (sha256,))
        return rows[0][0] if rows else None

    # Claims

    def add(self, claim: Claim, idempotency_key: str) -> str:
        """Store a new claim. A repeated key returns the ID of the first one."""
        body = claim.model_copy(update={"history": []}).model_dump_json()
        self._run("INSERT INTO claims (claim_id, idempotency_key, claim) VALUES (?, ?, ?)"
                  " ON CONFLICT (idempotency_key) DO NOTHING",
                  (claim.claim_id, idempotency_key, body))
        found = self.id_for_key(idempotency_key)
        if found is None:
            raise ServiceError("the claim was not stored")
        return found

    def id_for_key(self, idempotency_key: str) -> str | None:
        rows = self._run("SELECT claim_id FROM claims WHERE idempotency_key = ?",
                         (idempotency_key,))
        return rows[0][0] if rows else None

    def _rows(self, clause: str, values: Sequence[Any] = ()) -> list[ClaimRow]:
        found = []
        for row in self._run(f"SELECT {', '.join(_COLUMNS)} FROM claims {clause}", values):
            data = dict(zip(_COLUMNS, row, strict=True))
            for name in ("routed", "flags", "claim"):
                data[name] = json.loads(data[name]) if data[name] else None
            found.append(ClaimRow.model_validate(data))
        return found

    def get(self, claim_id: str) -> ClaimRow | None:
        rows = self._rows("WHERE claim_id = ?", (claim_id,))
        return rows[0] if rows else None

    def next_unfinished(self) -> ClaimRow | None:
        """The oldest one. Claims are finished in order, so each sees all earlier ones."""
        marks = ", ".join("?" * len(UNFINISHED))
        rows = self._rows(f"WHERE state IN ({marks}) ORDER BY number LIMIT 1", UNFINISHED)
        return rows[0] if rows else None

    def others(self, claim_id: str) -> list[ClaimRow]:
        return self._rows("WHERE claim_id != ? ORDER BY number", (claim_id,))

    def in_state(self, state: State) -> list[ClaimRow]:
        return self._rows("WHERE state = ? ORDER BY number", (state,))

    def add_attempt(self, claim_id: str) -> None:
        self._run("UPDATE claims SET attempts = attempts + 1 WHERE claim_id = ?", (claim_id,))

    def move(
        self, claim_id: str, before: State, after: State, *, bundle_id: str | None = None,
        routed: Routed | None = None, flags: Sequence[Flag] | None = None,
        amount_paid: int = 0, decided_by: DecidedBy | None = None,
    ) -> None:
        """Change the state only if it is still `before`, so two writers can't both act."""
        changed = self._run(
            "UPDATE claims SET state = ?, bundle_id = COALESCE(?, bundle_id),"
            " routed = COALESCE(?, routed), flags = COALESCE(?, flags), amount_paid = ?,"
            " decided_by = COALESCE(?, decided_by)"
            " WHERE claim_id = ? AND state = ? RETURNING claim_id",
            (after, bundle_id, routed.model_dump_json() if routed else None,
             None if flags is None else json.dumps([f.model_dump() for f in flags]),
             amount_paid, decided_by, claim_id, before),
        )
        if not changed:
            raise ServiceError(f"{claim_id} is not in the state {before}")

    def with_history(self, row: ClaimRow) -> Claim:
        """The claim with everything claimed before it, by anyone.

        Claims still waiting for a person count too. Otherwise the same receipt could be sent
        again and be paid while the first one waits. So do claims a person rejected, or leaving
        out what the person objected to would get the same photo paid. Only claims rejected by
        the rules don't count.
        """
        past = [PastClaim.model_validate_json(body) for (body,) in
                self._run("SELECT body FROM past_claims ORDER BY claim_id")]
        earlier = self._rows("WHERE number < ? AND (state != 'rejected' OR decided_by = 'human')"
                             " ORDER BY number",
                             (row.number,))
        return row.claim.model_copy(update={"history": past + [_as_past(e) for e in earlier]})

    # Records of what people and candidate bundles decided

    def add_human_decision(
        self, claim_id: str, reviewer_id: str, action: str, amount: int | None
    ) -> None:
        self._run("INSERT INTO human_decisions (at, claim_id, reviewer_id, action, amount)"
                  " VALUES (?, ?, ?, ?, ?)",
                  (datetime.now(UTC).isoformat(timespec="seconds"), claim_id, reviewer_id,
                   action, amount))

    def human_decisions(self) -> list[tuple[str, str, str, int | None]]:
        return self._run("SELECT claim_id, reviewer_id, action, amount FROM human_decisions"
                         " ORDER BY number")

    def add_shadow(self, claim_id: str, bundle_id: str, outcome: str, amount: int) -> None:
        self._run("INSERT OR REPLACE INTO shadow_results VALUES (?, ?, ?, ?)",
                  (claim_id, bundle_id, outcome, amount))

    def shadow_results(self) -> list[tuple[str, str, str, int]]:
        return self._run("SELECT * FROM shadow_results ORDER BY claim_id, bundle_id")
