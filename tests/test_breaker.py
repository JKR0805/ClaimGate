import pytest

from claimgate.errors import BreakerOpen, NotStored
from claimgate.serve.breaker import Breaker
from fakes import FakeClock


def fail() -> str:
    raise TimeoutError


def missing() -> str:
    raise NotStored("none")


def call(breaker: Breaker, make=lambda: "ok"):  # type: ignore[no-untyped-def]
    return breaker.call(make, failed=lambda r: r == "bad")


def opened(clock: FakeClock) -> Breaker:
    breaker = Breaker(clock=clock)
    for _ in range(5):
        with pytest.raises(TimeoutError):
            call(breaker, fail)
    return breaker


def test_opens_after_five_failures_in_a_row() -> None:
    breaker = Breaker(clock=FakeClock())
    for _ in range(4):
        with pytest.raises(TimeoutError):
            call(breaker, fail)
    assert breaker.state == "closed" and call(breaker) == "ok"  # a success starts the count again
    for _ in range(4):
        assert call(breaker, lambda: "bad") == "bad"
    assert breaker.state == "closed"
    call(breaker, lambda: "bad")
    assert breaker.state == "open"
    with pytest.raises(BreakerOpen):
        call(breaker, lambda: pytest.fail("the model was called"))


def test_one_trial_after_the_wait_then_closes_or_opens_again() -> None:
    clock = FakeClock()
    breaker = opened(clock)
    clock.now = 29.9
    with pytest.raises(BreakerOpen):
        call(breaker)
    clock.now = 30

    def nested() -> str:
        with pytest.raises(BreakerOpen):  # only one trial at a time
            call(breaker)
        raise TimeoutError

    with pytest.raises(TimeoutError):
        call(breaker, nested)
    assert breaker.state == "open"  # the wait starts again
    clock.now = 60
    assert call(breaker) == "ok" and breaker.state == "closed"


def test_missing_answers_say_nothing_about_the_model() -> None:
    clock = FakeClock()
    breaker = Breaker(clock=clock)
    for _ in range(9):
        with pytest.raises(NotStored):
            call(breaker, missing)
    assert breaker.state == "closed"
    breaker = opened(clock)
    clock.now = 30
    with pytest.raises(NotStored):
        call(breaker, missing)
    assert breaker.state == "half_open" and call(breaker) == "ok"
