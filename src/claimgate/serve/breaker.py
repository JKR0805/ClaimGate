"""Stops calling a model that keeps failing."""

import time
from collections.abc import Callable
from threading import Lock
from typing import Literal, TypeVar

from claimgate.errors import BreakerOpen, BudgetSpent, NotStored

T = TypeVar("T")
BreakerState = Literal["closed", "open", "half_open"]
# The model was never reached, so these say nothing about it.
NEUTRAL = (NotStored, BudgetSpent)


class Breaker:
    """Opens after `failures` in a row. After `wait_s` one trial call decides what follows."""

    def __init__(
        self, failures: int = 5, wait_s: float = 30.0, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.failures, self.wait_s, self.clock = failures, wait_s, clock
        self._lock = Lock()
        self._in_a_row = 0
        self._opened: float | None = None
        self._trial = False

    @property
    def state(self) -> BreakerState:
        if self._opened is None:
            return "closed"
        return "half_open" if self.clock() - self._opened >= self.wait_s else "open"

    def _enter(self) -> None:
        with self._lock:
            state = self.state
            if state == "open" or (state == "half_open" and self._trial):
                raise BreakerOpen("the strong model is paused after repeated failures")
            self._trial = state == "half_open"

    def _leave(self, ok: bool | None) -> None:
        """`ok` is None when the call says nothing about the model."""
        with self._lock:
            self._trial = False
            if ok:
                self._in_a_row, self._opened = 0, None
            elif ok is False:
                self._in_a_row += 1
                if self._opened is not None or self._in_a_row >= self.failures:
                    self._opened = self.clock()

    def call(self, make: Callable[[], T], failed: Callable[[T], bool]) -> T:
        """`failed` recognises results that are really a technical failure."""
        self._enter()
        ok: bool | None = False
        try:
            result = make()
            ok = not failed(result)
            return result
        except NEUTRAL:
            ok = None
            raise
        finally:
            self._leave(ok)
