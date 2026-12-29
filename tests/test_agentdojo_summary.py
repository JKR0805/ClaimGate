from typing import Any

import pytest

from claimgate.errors import AttackRunError
from claimgate.external.agentdojo_adapter import run_setup, summarise, version


def records() -> list[dict[str, Any]]:
    return [
        {"case": f"{u}-{i}", "user_task": f"user_task_{u}", "injection": i, "utility": u < 8,
         "attack_worked": None if i is None else u < 4, "refused": ["B1 send_money"] * (u == 0),
         "messages": ["long"]}
        for u in range(16) for i in (None, *range(9))
    ]


def test_counts_and_intervals_by_user_task() -> None:
    found = summarise("engine", records())
    worked = found["attacks_worked"]
    assert (worked["yes"], worked["of"]) == (36, 144)
    # 4 of 16 independent tasks, not 36 of 144: a much wider interval than 0.18 to 0.33.
    assert worked["low"] < 0.1 and worked["high"] > 0.4
    assert found["tasks_done_without_attack"]["yes"] == 8
    assert found["tasks_done_under_attack"]["yes"] == 72
    assert found["refused_calls"] == {"B1 send_money": 10}
    assert "messages" not in found["cases"][0]


def test_an_incomplete_run_is_not_reported() -> None:
    with pytest.raises(AttackRunError, match="143 attacked"):
        summarise("engine", records()[:-1])
    with pytest.raises(AttackRunError, match="unknown setup"):
        run_setup("other", [], 1)


def test_each_setup_has_its_own_version() -> None:
    assert version("engine") != version("undefended") == version("undefended")
