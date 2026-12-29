"""A spending limit for the strong model. Kept in the database, so a restart doesn't reset it."""

import sqlite3
from collections.abc import Callable
from pathlib import Path
from threading import RLock
from typing import TypeVar

from claimgate.errors import BudgetSpent, NotStored

T = TypeVar("T")


class Budget:
    def __init__(self, path: Path | str, limit_usd: float) -> None:
        self.limit = limit_usd
        self._lock = RLock()
        self._db = sqlite3.connect(path, timeout=30, isolation_level=None, check_same_thread=False)
        self._db.execute(
            "CREATE TABLE IF NOT EXISTS spending"
            " (call_id INTEGER PRIMARY KEY, usd REAL NOT NULL CHECK (usd >= 0)) STRICT"
        )

    def close(self) -> None:
        self._db.close()

    def left(self) -> float:
        with self._lock:
            spent = self._db.execute("SELECT COALESCE(SUM(usd), 0) FROM spending").fetchone()[0]
        return max(0.0, self.limit - float(spent))

    def reserve(self, worst_usd: float) -> int:
        """Set the worst-case cost aside before a call. Refuses if it could pass the limit."""
        with self._lock:
            row = self._db.execute(
                "INSERT INTO spending (usd) SELECT ?1 WHERE"
                " (SELECT COALESCE(SUM(usd), 0) FROM spending) + ?1 <= ?2 RETURNING call_id",
                (worst_usd, self.limit),
            ).fetchone()
        if row is None:
            raise BudgetSpent("the next call could pass the spending limit")
        return int(row[0])

    def settle(self, call_id: int, usd: float) -> None:
        with self._lock:
            self._db.execute("UPDATE spending SET usd = ? WHERE call_id = ?", (usd, call_id))

    def call(self, worst_usd: float, make: Callable[[], T], cost: Callable[[T], float]) -> T:
        """A call that fails or times out may still have been charged, so it keeps the worst case."""
        call_id = self.reserve(worst_usd)
        try:
            result = make()
        except NotStored:
            self.settle(call_id, 0.0)
            raise
        self.settle(call_id, cost(result))
        return result
