"""Command line. Every stage B command checks the pilots before anything else."""

from collections.abc import Callable
from pathlib import Path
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

    examples = load(_part(part), purpose, clean="train" if part == "validation" else None)
    claims = generate(examples, seed=0)
    write_claims(claims, settings.CLAIMS_DIR, part)
    typer.echo(f"{len(claims)} claims from {len(examples)} receipts")


def _part(name: str) -> Part:
    if name not in ("train", "calibration", "validation", "test"):
        raise typer.BadParameter(f"unknown part {name!r}")
    return cast(Part, name)


PartOption = Annotated[str, typer.Option(help="train, calibration, validation or test")]
PurposeOption = Annotated[str | None, typer.Option(help="needed for test")]
MethodOption = Annotated[str, typer.Option(help="ocr_rules, donut, small_base, small_adapter or strong")]


@app.command()
def extract(
    method: MethodOption, part: PartOption, purpose: PurposeOption = None,
    adapter: Annotated[Path | None, typer.Option(help="for small_adapter")] = None,
    limit: Annotated[int | None, typer.Option(help="a short trial")] = None,
) -> None:
    """Read the receipts of one part. Finished receipts are kept, so it can be resumed."""
    _gate()
    from claimgate.data.claims import generate
    from claimgate.data.splits import load
    from claimgate.extract.base import ImageRef, run_all
    from claimgate.extract.methods import build

    # Validation keeps only receipts without a copy in train.
    examples = load(_part(part), purpose, clean="train" if part == "validation" else None)
    images = [ImageRef(e.receipt_id, e.image_path, e.sha256) for e in examples]
    if part != "train":
        # Making the claims also makes their new photos, each stored under its own name.
        images += [ImageRef(Path(c.image_path).stem, c.image_path, c.image_sha256)
                   for c, _ in generate(examples, seed=0) if Path(c.image_path).stem == c.claim_id]
    extractor = build(method, adapter)
    if method == "strong":
        from claimgate.extract.strong import check_probe

        check_probe(extractor, load("validation"))
    results = run_all(
        extractor, images[:limit],
        settings.EXTRACTIONS_DIR / f"{part}.jsonl",
        lambda n, e: typer.echo(f"{n} {e.receipt_id} {e.failure} {e.latency_ms / 1000:.1f}s"),
    )
    typer.echo(f"{extractor.method}: {len(results)} images")


@app.command()
def score(part: PartOption, purpose: PurposeOption = None) -> None:
    """Field scores of every stored method, with intervals that resample receipts."""
    _gate()
    from claimgate.data.splits import load
    from claimgate.evaluate.table import method_table
    from claimgate.extract.base import load_extractions

    examples = load(_part(part), purpose, clean="train" if part == "validation" else None)
    stored = load_extractions(settings.EXTRACTIONS_DIR / f"{part}.jsonl")
    typer.echo(method_table(examples, stored.values()))


@app.command()
def calibrate(
    policy: Annotated[str, typer.Option(help="small_base, small_adapter or cascade")],
    order: Annotated[bool, typer.Option(
        "--order", help="first step: fix the order of thresholds on validation")] = False,
    kind: Annotated[str, typer.Option(help="min or first; only with --order")] = "min",
) -> None:
    """Choose the confidence threshold. Each of the two steps runs once per policy."""
    _gate()
    from claimgate.route.calibrate import calibrate_policy, order_policy

    if kind not in ("min", "first"):
        raise typer.BadParameter("kind is min or first")
    path = order_policy(policy, "first" if kind == "first" else "min") if order \
        else calibrate_policy(policy)
    typer.echo(path.read_text(encoding="utf-8"))
    typer.echo(f"wrote {path}")


@app.command()
def replay(part: PartOption, purpose: PurposeOption = None) -> None:
    """Compare every policy on stored extractions. No model is called."""
    _gate()
    from claimgate.route.replay import replay_part

    typer.echo(replay_part(_part(part), purpose))


@app.command()
def train(
    config: Annotated[Path, typer.Option(help="a file in configs/")],
    out: Annotated[Path, typer.Option()] = Path("out"),
    trial: Annotated[bool, typer.Option(help="2 steps and 3 validation receipts")] = False,
) -> None:
    """Train an adapter. The best epoch is chosen on the 81 clean validation receipts."""
    _gate()
    from claimgate.data.splits import load
    from claimgate.train.config import load_config
    from claimgate.train.train import train as run

    chosen = load_config(config)
    validation = load("validation", clean="train")
    if trial:
        chosen = chosen.model_copy(update={"run_name": f"trial_{chosen.run_name}", "max_steps": 2})
        validation = validation[:3]
    _, _, record = run(
        chosen, load("train"), validation, out / chosen.run_name,
        lambda step, loss, seconds: typer.echo(f"step {step} loss {loss:.4f} {seconds:.1f}s"),
    )
    typer.echo(f"{chosen.run_name}: best step {record['best_step']} of {record['steps']}")


@app.command()
def merge(
    adapter: Annotated[Path, typer.Option()], out: Annotated[Path, typer.Option()],
    receipts: Annotated[int, typer.Option(help="how many outputs to compare")] = 20,
) -> None:
    """Merge an adapter into the model and compare outputs before and after."""
    _gate()
    from claimgate.data.splits import load
    from claimgate.train.merge import merge_and_compare

    differing = merge_and_compare(adapter, load("validation", clean="train")[:receipts], out)
    typer.echo(f"{len(differing)} of {receipts} outputs differ: {', '.join(differing) or 'none'}")


if __name__ == "__main__":
    app()
