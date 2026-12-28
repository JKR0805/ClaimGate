"""Command line. Every stage B command checks the pilots before anything else."""

from collections.abc import Callable
from typing import Annotated, cast

import typer

from claimgate import settings
from claimgate.errors import PilotsNotDone
from claimgate.pilots import pilot_problems, require_pilots
from claimgate.schema import Part

app = typer.Typer(no_args_is_help=True, help="ClaimGate")
data_app = typer.Typer(no_args_is_help=True, help="Dataset commands")
pilots_app = typer.Typer(no_args_is_help=True, help="Pilot status")
release_app = typer.Typer(no_args_is_help=True, help="Release bundles (stage B)")
external_app = typer.Typer(no_args_is_help=True, help="External benchmarks (stage B)")
app.add_typer(data_app, name="data")
app.add_typer(pilots_app, name="pilots")
app.add_typer(release_app, name="release")
app.add_typer(external_app, name="external")

STAGE_B: list[tuple[typer.Typer, str, tuple[str, ...]]] = [
    (app, "extract", ("extract",)),
    (app, "score", ("score",)),
    (app, "train", ("train",)),
    (app, "merge", ("merge",)),
    (app, "calibrate", ("calibrate",)),
    (app, "replay", ("replay",)),
    (app, "serve", ("serve",)),
    (app, "attack", ("attack",)),
    (release_app, "check", ("release", "check")),
    (release_app, "promote", ("release", "promote")),
    (release_app, "rollback", ("release", "rollback")),
    (external_app, "agentdojo", ("external", "agentdojo")),
    (external_app, "reimburse", ("external", "reimburse")),
]


def _gate() -> None:
    try:
        require_pilots(settings.PILOTS_PATH)
    except PilotsNotDone as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(3) from error


def _stage_b(name: str) -> Callable[[typer.Context], None]:
    def command(ctx: typer.Context) -> None:
        _gate()
        typer.echo(f"`{name}` belongs to stage B and is not built yet.", err=True)
        raise typer.Exit(4)

    return command


for _parent, _name, _path in STAGE_B:
    _parent.command(
        _name,
        help="Stage B: blocked until the pilots are recorded.",
        context_settings={"allow_extra_args": True, "ignore_unknown_options": True},
    )(_stage_b(" ".join(_path)))


@pilots_app.command("status")
def pilots_status() -> None:
    problems = pilot_problems(settings.PILOTS_PATH)
    if not problems:
        typer.echo("All three pilots are recorded. Stage B is open.")
        return
    typer.echo("Stage B is closed.")
    for name, why in problems.items():
        typer.echo(f"  {name}: {why}")


@data_app.command("prepare")
def data_prepare() -> None:
    """Download CORD at the pinned revision and cache images and labels."""
    from claimgate.data.cord import prepare

    typer.echo(prepare().summary())


@data_app.command("split")
def data_split() -> None:
    """Write data/splits.json and data/validation_clean.json, once each."""
    from claimgate.data.splits import make_splits, make_validation_clean

    if not settings.SPLITS_PATH.exists():
        typer.echo(make_splits(seed=0).summary())
    repeats = make_validation_clean()
    typer.echo(
        f"validation receipts with a copy: {len(repeats.train)} in train, "
        f"{len(repeats.calibration)} in calibration"
    )


@data_app.command("audit")
def data_audit() -> None:
    """Measure the labels of the official training and validation receipts."""
    _gate()
    from claimgate.data.audit import write_audit

    typer.echo(f"wrote {write_audit()}")


@data_app.command("claims")
def data_claims(
    part: Annotated[str, typer.Option(help="train, calibration, validation or test")],
    purpose: Annotated[str | None, typer.Option(help="needed for test")] = None,
) -> None:
    """Write the claims of one part, and their truth in a separate file."""
    _gate()
    from claimgate.data.claims import generate, write_claims
    from claimgate.data.splits import load

    if part not in ("train", "calibration", "validation", "test"):
        raise typer.BadParameter(f"unknown part {part!r}")
    examples = load(cast(Part, part), purpose, clean="train" if part == "validation" else None)
    claims = generate(examples, seed=0)
    write_claims(claims, settings.CLAIMS_DIR, part)
    typer.echo(f"{len(claims)} claims from {len(examples)} receipts")


if __name__ == "__main__":
    app()
