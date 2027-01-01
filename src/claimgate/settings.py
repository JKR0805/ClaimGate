"""Paths, pinned revisions and API key lookup."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_CACHE = ROOT / "data_cache"
SPLITS_PATH = ROOT / "data" / "splits.json"
VALIDATION_CLEAN_PATH = ROOT / "data" / "validation_clean.json"
# Version 1 is at the git tag `v1`. Its claims and results stay in the folders above these.
CLAIMS_DIR = ROOT / "data" / "claims" / "v2"
TEST_LOG = ROOT / "results" / "test_access.log"
PILOTS_PATH = ROOT / "docs" / "pilots.yaml"
PILOT_RUNS = ROOT / "runs" / "pilots"
EXTRACTIONS_DIR = ROOT / "runs" / "extractions"
CALIBRATION_DIR = ROOT / "results" / "calibration" / "v2"
TEST_TABLES_DIR = ROOT / "results" / "test" / "v2"
L4_SECONDS_PATH = ROOT / "results" / "l4_seconds.json"
PRICES_DIR = ROOT / "prices"
BUNDLES_DIR = ROOT / "bundles"
RELEASES_DIR = ROOT / "runs" / "releases"
RELEASE_GATE_PATH = ROOT / "bundles" / "release_gate.yaml"
SERVICE_DIR = ROOT / "runs" / "service"
EMPLOYEES_PATH = ROOT / "data" / "employees.json"
PROMPTS_DIR = ROOT / "prompts"

CORD_REPO = "naver-clova-ix/cord-v2"
CORD_REVISION = "7f0115a4b758a71d6473b8d085751692da2fef98"
SMALL_MODEL = "Qwen/Qwen3-VL-2B-Instruct"
SMALL_REVISION = "89644892e4d85e24eaac8bacfd4f463576704203"
DONUT_MODEL = "naver-clova-ix/donut-base-finetuned-cord-v2"
DONUT_REVISION = "8003d433113256b4ce3a0f5bf604b29ff78a7451"
STRONG_MODEL = "Qwen/Qwen3-VL-8B-Instruct"
STRONG_REVISION = "0c351dd01ed87e9c1b53cbc748cba10e6187ff3b"
STRONG_KEY_NAME = "NVIDIA_NIM_API_KEY"  # the name LiteLLM reads
STRONG_KEY_ALIAS = "NVIDIA_API_KEY"


def load_env(path: Path | None = None) -> None:
    """Read `.env` into the environment. Existing variables win. Values are never logged."""
    env = path or ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8-sig").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name and not name.startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))
    if alias := os.environ.get(STRONG_KEY_ALIAS):
        os.environ.setdefault(STRONG_KEY_NAME, alias)


def has_strong_key() -> bool:
    load_env()
    return bool(os.environ.get(STRONG_KEY_NAME))


def resolve(path: str) -> Path:
    """Stored paths are relative to the project, so records work on any machine."""
    p = Path(path)
    return p if p.is_absolute() else ROOT / p


def relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.resolve().as_posix()
