from pathlib import Path

import pytest

from claimgate import settings
from claimgate.errors import TrainingGuardError
from claimgate.schema import Example, Part, Receipt
from claimgate.train.config import TrainConfig, load_config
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


def test_search_configs() -> None:
    found = {(c.lora_r, c.learning_rate) for path in sorted((settings.ROOT / "configs").glob("r*.yaml"))
             if (c := load_config(path)) and c.run_name == path.stem and c.lora_alpha == 2 * c.lora_r
             and c.image_max_pixels == 1_003_520 and total_steps(c, 600) == 114}
    assert found == {(8, 1e-4), (8, 2e-4), (32, 1e-4), (32, 2e-4)}


def test_seed_and_data_size_configs() -> None:
    configs = settings.ROOT / "configs"
    chosen = load_config(configs / "r8_lr2e-4.yaml")
    changes: dict[str, dict[str, int]] = {
        "seed1": {"seed": 1}, "seed2": {"seed": 2},
        "n150": {"n_train": 150, "max_steps": 114}, "n300": {"n_train": 300, "max_steps": 114},
    }
    for name, change in changes.items():
        found = load_config(configs / f"{name}.yaml")
        assert found == chosen.model_copy(update={"run_name": name, **change})
        assert total_steps(found, found.n_train) == total_steps(chosen, 600)
