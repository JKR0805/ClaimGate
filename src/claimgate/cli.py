"""Command line. Every stage B command checks the pilots before anything else."""

from pathlib import Path
from typing import Annotated, Literal, cast

import typer

from claimgate import settings
from claimgate.errors import BundleError, PilotsNotDone, ServiceError
from claimgate.pilots import pilot_problems, require_pilots
from claimgate.schema import Part

app = typer.Typer(no_args_is_help=True, help="ClaimGate")
data_app = typer.Typer(no_args_is_help=True, help="Dataset commands")
pilots_app = typer.Typer(no_args_is_help=True, help="Pilot status")
release_app = typer.Typer(no_args_is_help=True, help="Release bundles")
external_app = typer.Typer(no_args_is_help=True, help="External benchmarks (stage B)")
app.add_typer(data_app, name="data")
app.add_typer(pilots_app, name="pilots")
app.add_typer(release_app, name="release")
app.add_typer(external_app, name="external")


def _gate() -> None:
    try:
        require_pilots(settings.PILOTS_PATH)
    except PilotsNotDone as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(3) from error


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
    from claimgate.data.label_sets import label_sets, photo_folder
    from claimgate.data.splits import load

    examples = load(_part(part), purpose, clean="train" if part == "validation" else None)
    for name, labelled in label_sets(_part(part), examples).items():
        claims = generate(labelled, seed=0, image_dir=photo_folder(name))
        write_claims(claims, settings.CLAIMS_DIR, name)
        typer.echo(f"{name}: {len(claims)} claims from {len(examples)} receipts")


@data_app.command("check-labels")
def data_check_labels(
    part: Annotated[str, typer.Option(help="the part to check")] = "test",
    answers: Annotated[Path | None, typer.Option(help="import the file the page made")] = None,
) -> None:
    """Make a page for checking labels by hand, or import its answers. No model is involved."""
    _gate()
    from claimgate.data.label_check import import_answers, write_page
    from claimgate.data.splits import load

    chosen = _part(part)
    purpose = "import hand-checked labels" if answers else "page for checking labels by hand"
    examples = load(chosen, purpose)
    if answers is None:
        page = write_page(chosen, examples, settings.ROOT / "runs" / "label_check" / f"{part}.html")
        typer.echo(f"wrote {page} with {len(examples)} receipts")
        return
    result = import_answers(answers, examples, settings.ROOT / "data" / f"{part}_corrections.json")
    typer.echo(f"{result.checked} checked, {len(result.corrections)} corrected, "
               f"{len(result.unreadable)} unreadable")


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
    from claimgate.data.label_sets import label_sets, new_photos
    from claimgate.data.splits import load
    from claimgate.extract.base import ImageRef, run_all
    from claimgate.extract.methods import build

    # Validation keeps only receipts without a copy in train.
    examples = load(_part(part), purpose, clean="train" if part == "validation" else None)
    images = {part: [ImageRef(e.receipt_id, e.image_path, e.sha256) for e in examples]}
    if part != "train":
        for name, labelled in label_sets(_part(part), examples).items():
            images.setdefault(name, []).extend(new_photos(name, labelled))
    extractor = build(method, adapter)
    if method == "strong":
        from claimgate.extract.strong import check_probe

        check_probe(extractor, load("validation"))
    for name, refs in images.items():
        results = run_all(
            extractor, refs[:limit],
            settings.EXTRACTIONS_DIR / f"{name}.jsonl",
            lambda n, e: typer.echo(f"{n} {e.receipt_id} {e.failure} {e.latency_ms / 1000:.1f}s"),
        )
        typer.echo(f"{extractor.method}: {len(results)} images of {name}")


def _report(part: str, name: str, text: str) -> None:
    """Results on the test part are also kept as a file."""
    typer.echo(text)
    if part == "test":
        out = settings.ROOT / "results" / "test" / f"{name}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text.rstrip() + "\n", encoding="utf-8", newline="\n")
        typer.echo(f"wrote {settings.relative(out)}")


@app.command()
def score(part: PartOption, purpose: PurposeOption = None) -> None:
    """Field scores of every stored method, with intervals that resample receipts."""
    _gate()
    from claimgate.evaluate.table import score_part

    _report(part, "extraction", score_part(_part(part), purpose))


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

    _report(part, "policies", replay_part(_part(part), purpose))


@app.command()
def serve(
    port: Annotated[int, typer.Option()] = 8000,
    budget: Annotated[float, typer.Option(help="spending limit for the strong model, USD")] = 1.0,
) -> None:
    """Run the service on this computer only. Needs a key for claimants and one for reviewers."""
    _gate()
    import uvicorn

    from claimgate.serve.app import build_service, create_app

    try:
        service = build_service(budget)
    except (BundleError, ServiceError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    uvicorn.run(create_app(service), host="127.0.0.1", port=port, workers=1)


@release_app.command("check")
def release_check(candidate: str) -> None:
    """Compare a bundle with the stable one on the validation claims, through EvalForge's gate."""
    _gate()
    from claimgate.serve.bundle import release_check as run

    try:
        result = run(candidate)
    except BundleError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(f"{'PASSED' if result.passed else 'BLOCKED'}: {candidate} against {result.stable}")
    for reason in result.reasons:
        typer.echo(f"  {reason}")
    for name, counts in result.wrong_payments.items():
        typer.echo(f"  {name}: {counts} automatic payments were wrong")
    raise typer.Exit(0 if result.passed else 2)


@release_app.command("promote")
def release_promote(
    candidate: str,
    to: Annotated[str, typer.Option(help="stable, shadow or partial")] = "stable",
    share: Annotated[float, typer.Option(help="of the claims, for partial")] = 0.0,
) -> None:
    """Release a bundle that passed its check."""
    _gate()
    from claimgate.serve.bundle import promote

    if to not in ("stable", "shadow", "partial"):
        raise typer.BadParameter("--to is stable, shadow or partial")
    try:
        active = promote(candidate, cast(Literal["stable", "shadow", "partial"], to), share)
    except BundleError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo(active.model_dump_json())


@release_app.command("rollback")
def release_rollback() -> None:
    """Withdraw the candidate, or return to the previous stable bundle if there is none."""
    _gate()
    from claimgate.serve.bundle import rollback

    try:
        typer.echo(rollback().model_dump_json())
    except BundleError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@app.command()
def attack(
    setup: Annotated[str, typer.Option(
        help="no_agent, undefended, prompt_only, engine, or engine_minus_ and a rule ID")],
    final: Annotated[bool, typer.Option("--final", help="also run the sealed attacks")] = False,
    workers: Annotated[int, typer.Option(help="the free endpoint refuses more than 3")] = 2,
    only: Annotated[list[str] | None, typer.Option(help="case IDs, for a short trial")] = None,
) -> None:
    """Run the attacks and the honest claims through one setup. Finished cases are kept."""
    _gate()
    from claimgate.attacks.run import run_setup
    from claimgate.errors import AttackRunError

    try:
        typer.echo(run_setup(setup, final, workers, only or [], typer.echo))
    except AttackRunError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@external_app.command("agentdojo")
def external_agentdojo(
    setup: Annotated[str, typer.Option(
        help="undefended, engine, spotlighting_with_delimiting or repeat_user_prompt")],
    workers: Annotated[int, typer.Option(help="the free endpoint refuses more than 3")] = 2,
    only: Annotated[list[str] | None, typer.Option(
        help="such as user_task_3-clean or user_task_3-injection_task_5, for a trial")] = None,
) -> None:
    """Run AgentDojo's banking suite through one setup. Finished cases are kept."""
    _gate()
    from claimgate.errors import AttackRunError
    from claimgate.external.agentdojo_adapter import run_setup

    try:
        typer.echo(run_setup(setup, only or [], workers))
    except AttackRunError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


@external_app.command("reimburse")
def external_reimburse(
    only: Annotated[list[str] | None, typer.Option(help="such as 2.4.1, for a trial")] = None,
    final: Annotated[bool, typer.Option("--final", help="the 122 final cases, once")] = False,
    small: Annotated[bool, typer.Option("--small", help="the 2B model, to try the code")] = False,
    out: Annotated[Path | None, typer.Option(help="where answers are kept")] = None,
) -> None:
    """Ask the strong model for payable amounts on ReimburseBench. Finished answers are kept."""
    _gate()
    from claimgate.errors import AttackRunError
    from claimgate.external.reimburse import run

    try:
        typer.echo(run(only or [], final, small, out, typer.echo))
    except AttackRunError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error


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
