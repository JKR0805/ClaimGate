from pathlib import Path

import pytest
from typer.testing import CliRunner

from claimgate import settings
from claimgate.cli import app
from claimgate.errors import PilotsNotDone
from claimgate.pilots import PILOTS, require_pilots


def write(path: Path, *entries: str) -> Path:
    path.write_text("\n".join(f"{n}: {e}" for n, e in zip(PILOTS, entries, strict=True)))
    return path


def test_missing_file_blocks(tmp_path: Path) -> None:
    with pytest.raises(PilotsNotDone):
        require_pilots(tmp_path / "none.yaml")


@pytest.mark.parametrize(
    "last",
    ["{status: pending}", "{status: fallback}", "{status: fallback, choice: ' '}",
     "{status: Pass!}", "null"],
)
def test_unfinished_blocks_and_is_named(tmp_path: Path, last: str) -> None:
    path = write(tmp_path / "p.yaml", "{status: pass}", "{status: pass}", last)
    with pytest.raises(PilotsNotDone, match=PILOTS[2]) as error:
        require_pilots(path)
    assert PILOTS[0] not in str(error.value)


def test_finished_allows(tmp_path: Path) -> None:
    require_pilots(
        write(tmp_path / "p.yaml", "{status: pass}", "{status: fallback, choice: x}",
              "{status: pass}")
    )


BUILT = {
    ("data", "check-labels"): [], ("data", "audit"): [], ("data", "claims"): ["--part", "test"],
    ("extract",): ["--method", "ocr_rules", "--part", "test"], ("score",): ["--part", "test"],
    ("train",): ["--config", "x.yaml"], ("merge",): ["--adapter", "x", "--out", "y"],
    ("serve",): [], ("release", "check"): ["x"], ("release", "promote"): ["x"],
    ("release", "rollback"): [], ("external", "agentdojo"): ["--setup", "engine"],
    ("external", "reimburse"): [],
    ("attack",): ["--setup", "engine"], ("calibrate",): ["--policy", "cascade"], ("replay",): ["--part", "test"],
}


@pytest.mark.parametrize("path", BUILT, ids=" ".join)
def test_every_stage_b_command_is_blocked(
    path: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pending = write(tmp_path / "p.yaml", "{status: pass}", "{status: pass}", "{status: pending}")
    monkeypatch.setattr(settings, "PILOTS_PATH", pending)
    result = CliRunner().invoke(app, [*path, *BUILT.get(path, ["--part", "test"])])
    assert result.exit_code == 3
