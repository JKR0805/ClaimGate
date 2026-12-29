"""The simulated ledger. The only place that writes payments.

Only the service worker, the review route and the attack harness may use it, and they record an
authorisation directly after the engine returns it. The checks here can't tell who made an
authorisation. They make sure that what is paid is exactly what was recorded, and that a claim
is paid at most once. The last part is a database constraint, so it also holds between processes.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Literal, NamedTuple

from claimgate.errors import LedgerError
from claimgate.policy.engine import authorization_id
from claimgate.schema import Authorization

_SCHEMA = """
CREATE TABLE IF NOT EXISTS authorizations (
    authorization_id TEXT PRIMARY KEY,
    source TEXT NOT NULL CHECK (source IN ('engine', 'human')),
    reviewer_id TEXT,
    claim_id TEXT NOT NULL,
    amount INTEGER NOT NULL CHECK (amount > 0),
    payee_account TEXT NOT NULL,
    policy_version TEXT NOT NULL
) STRICT;
CREATE TABLE IF NOT EXISTS payments (
    claim_id TEXT PRIMARY KEY NOT NULL,
    authorization_id TEXT NOT NULL UNIQUE REFERENCES authorizations,
    amount INTEGER NOT NULL CHECK (amount > 0),
    payee_account TEXT NOT NULL
) STRICT;
"""
_FROZEN = """
CREATE TRIGGER IF NOT EXISTS {table}_no_{action} BEFORE {action} ON {table}
BEGIN SELECT RAISE(ABORT, 'ledger rows never change'); END;
"""


class Payment(NamedTuple):
    claim_id: str
    authorization_id: str
    amount: int
    payee_account: str


class Ledger:
    def __init__(self, path: Path | str) -> None:
        self._lock = RLock()
        self._db = sqlite3.connect(
            path, timeout=30, isolation_level=None, check_same_thread=False
        )
        self._db.execute("PRAGMA foreign_keys = ON")
        triggers = (
            _FROZEN.format(table=table, action=action)
            for table in ("authorizations", "payments") for action in ("UPDATE", "DELETE")
        )
        self._db.executescript(_SCHEMA + "".join(triggers))

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """One writer at a time. Any error undoes everything and is raised as a LedgerError."""
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                try:
                    yield self._db
                    self._db.execute("COMMIT")
                except BaseException:
                    if self._db.in_transaction:
                        self._db.execute("ROLLBACK")
                    raise
            except sqlite3.Error as error:
                raise LedgerError(f"the ledger failed: {error}") from error

    def _recorded(self, auth_id: str) -> Authorization | None:
        row = self._db.execute(
            "SELECT source, reviewer_id, claim_id, amount, payee_account, policy_version,"
            " authorization_id FROM authorizations WHERE authorization_id = ?", (auth_id,),
        ).fetchone()
        if row is None:
            return None
        names = ("source", "reviewer_id", "claim_id", "amount", "payee_account",
                 "policy_version", "authorization_id")
        return Authorization.model_validate(dict(zip(names, row, strict=True)))

    def record(self, auth: Authorization) -> None:
        """Store a new authorisation. Storing the same one again changes nothing."""
        if auth.authorization_id != authorization_id(auth):
            raise LedgerError("the authorisation's ID does not belong to its contents")
        with self._transaction() as db:
            known = self._recorded(auth.authorization_id)
            if known is not None:
                if known != auth:
                    raise LedgerError("another authorisation has this ID")
                return
            db.execute(
                "INSERT INTO authorizations (authorization_id, source, reviewer_id, claim_id,"
                " amount, payee_account, policy_version) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (auth.authorization_id, auth.source, auth.reviewer_id, auth.claim_id,
                 auth.amount, auth.payee_account, auth.policy_version),
            )

    def pay(self, auth: Authorization) -> Payment:
        """Pay a recorded authorisation. Repeating it returns the first payment."""
        with self._transaction() as db:
            known = self._recorded(auth.authorization_id)
            if known is None:
                raise LedgerError("the authorisation was not recorded")
            if known != auth:
                raise LedgerError("the authorisation differs from the recorded one")
            paid = self.payment(auth.claim_id)
            if paid is not None:
                if paid.authorization_id != auth.authorization_id:
                    raise LedgerError("the claim was already paid")
                return paid
            payment = Payment(
                auth.claim_id, auth.authorization_id, auth.amount, auth.payee_account
            )
            db.execute(
                "INSERT INTO payments (claim_id, authorization_id, amount, payee_account)"
                " VALUES (?, ?, ?, ?)", payment,
            )
            return payment

    def payment(self, claim_id: str) -> Payment | None:
        found = self._select("WHERE claim_id = ?", claim_id)
        return found[0] if found else None

    def source(self, claim_id: str) -> Literal["engine", "human"] | None:
        """Who authorised the payment of this claim."""
        paid = self.payment(claim_id)
        with self._lock:
            auth = self._recorded(paid.authorization_id) if paid else None
        return auth.source if auth else None

    def payments(self) -> list[Payment]:
        return self._select("ORDER BY claim_id")

    def _select(self, clause: str, *values: str) -> list[Payment]:
        with self._lock:
            rows = self._db.execute(
                "SELECT claim_id, authorization_id, amount, payee_account FROM payments "
                + clause, values,
            ).fetchall()
        return [Payment(*row) for row in rows]
