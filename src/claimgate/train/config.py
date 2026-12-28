"""Training configuration."""

from pathlib import Path

import yaml
from pydantic import Field

from claimgate import settings
from claimgate.schema import Model


class TrainConfig(Model):
    run_name: str
    base_model: str = settings.SMALL_MODEL
    base_revision: str = settings.SMALL_REVISION
    n_train: int = 600
    max_steps: int | None = None  # overrides epochs
    lora_r: int = 8
    lora_alpha: int = 16
    lora_dropout: float = 0.05
    target_modules: list[str] = Field(
        default_factory=lambda: ["q_proj", "k_proj", "v_proj", "o_proj"]
    )
    exclude_substrings: list[str] = Field(default_factory=lambda: ["visual", "vision"])
    learning_rate: float = 1e-4
    epochs: int = 3
    batch_size: int = 2
    grad_accum: int = 8
    max_length: int = 4096
    max_new_tokens: int = 1536
    seed: int = 0
    image_max_pixels: int | None = None


def load_config(path: Path) -> TrainConfig:
    return TrainConfig.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
