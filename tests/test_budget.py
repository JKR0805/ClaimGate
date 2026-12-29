from pathlib import Path

import pytest

from claimgate.errors import BudgetSpent, NotStored
from claimgate.serve.budget import Budget


def fail(error: type[Exception]) -> float:
    raise error


def test_settles_at_the_real_cost_and_refuses_what_could_pass_the_limit(tmp_path: Path) -> None:
    budget = Budget(tmp_path / "b.sqlite", 1.0)
    budget.call(0.6, lambda: 0.3, cost=lambda r: r)
    assert budget.left() == pytest.approx(0.7)
    called = []
    with pytest.raises(BudgetSpent):
        budget.call(0.71, lambda: called.append(1), cost=lambda r: 0.0)
    assert called == [] and budget.left() == pytest.approx(0.7)
    budget.call(0.7, lambda: 0.7, cost=lambda r: r)
    assert budget.left() == pytest.approx(0.0)


def test_a_failed_call_keeps_the_worst_case_and_a_missing_answer_is_free(tmp_path: Path) -> None:
    budget = Budget(tmp_path / "b.sqlite", 1.0)
    with pytest.raises(TimeoutError):
        budget.call(0.4, lambda: fail(TimeoutError), cost=lambda r: r)
    with pytest.raises(NotStored):
        budget.call(0.4, lambda: fail(NotStored), cost=lambda r: r)
    assert budget.left() == pytest.approx(0.6)


def test_two_reservations_cannot_share_the_same_money_and_a_restart_keeps_it(
    tmp_path: Path,
) -> None:
    first, second = (Budget(tmp_path / "b.sqlite", 1.0) for _ in range(2))
    first.reserve(0.6)
    with pytest.raises(BudgetSpent):
        second.reserve(0.6)
    first.close()
    assert Budget(tmp_path / "b.sqlite", 1.0).left() == pytest.approx(0.4)
