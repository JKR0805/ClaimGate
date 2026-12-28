from pathlib import Path

import pytest

from claimgate.errors import TrainingGuardError
from claimgate.schema import Example, Part, Receipt
from claimgate.train.config import TrainConfig
from claimgate.train.train import learning_rate_factor, resolve_targets, total_steps, train


def example(part: Part) -> Example:
    return Example(receipt_id=part, part=part, image_path="x", sha256="", phash="0",
                   target=Receipt())


@pytest.mark.parametrize("part", ["calibration", "validation", "test"])
def test_other_parts_are_refused(part: Part, tmp_path: Path) -> None:
    with pytest.raises(TrainingGuardError, match=part):
        train(TrainConfig(run_name="t"), [example("train"), example(part)], None, tmp_path)


def test_no_examples_is_refused(tmp_path: Path) -> None:
    with pytest.raises(TrainingGuardError):
        train(TrainConfig(run_name="t"), [], None, tmp_path)


def test_targets_leave_out_vision() -> None:
    names = ["model.visual.blocks.0.attn.q_proj", "model.language_model.layers.0.self_attn.q_proj",
             "lm_head"]
    assert resolve_targets(names, ["q_proj"], ["visual"]) == [names[1]]
    with pytest.raises(ValueError):
        resolve_targets(names, ["k_proj"], ["visual"])


def test_steps_and_schedule() -> None:
    pilot = TrainConfig(run_name="p", epochs=30, batch_size=1, grad_accum=1)
    assert total_steps(pilot, 16) == 480
    assert total_steps(TrainConfig(run_name="f"), 600) == 114
    assert total_steps(TrainConfig(run_name="m", max_steps=7), 600) == 7
    assert learning_rate_factor(0, 100) == pytest.approx(0.2)
    assert learning_rate_factor(4, 100) == pytest.approx(1.0)
    assert learning_rate_factor(99, 100) < 0.01
