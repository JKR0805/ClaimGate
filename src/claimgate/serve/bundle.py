"""Release bundles: everything that decides how a claim is read and routed, under one ID."""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from claimgate import settings
from claimgate.errors import BundleError
from claimgate.extract.prompt import prompt_hash
from claimgate.policy.rules import load_policy
from claimgate.route.calibrate import load_calibration
from claimgate.route.confidence import Kind
from claimgate.schema import Model

PolicyName = Literal["small_base", "small_adapter", "cascade"]
Mode = Literal["off", "shadow", "partial"]
PROMPT = "extract_v1"


def file_hash(path: Path) -> str:
    """Git may change line endings, so they are left out."""
    if not path.is_file():
        raise BundleError(f"{path.name} is missing")
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


class Bundle(Model):
    bundle_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,60}$")
    policy: PolicyName
    small_model: str
    small_revision: str
    small_method: str
    adapter: str | None
    adapter_hash: str | None
    strong_model: str | None
    strong_revision: str | None
    prompt_hashes: dict[str, str]
    confidence: Kind
    threshold: float
    calibration_hash: str
    policy_version: str

    def digest(self) -> str:
        body = json.dumps(self.model_dump(), sort_keys=True)
        return hashlib.sha256(body.encode()).hexdigest()


def describe(bundle_id: str, policy: PolicyName, adapter: Path | None = None) -> Bundle:
    """The bundle for a calibrated policy, from the files as they are now."""
    from claimgate.train.train import adapter_hash

    saved = load_calibration(policy)
    if saved is None or saved["chosen"] is None:
        raise BundleError(f"{policy} has no calibrated threshold")
    if (policy == "small_base") != (adapter is None):
        raise BundleError("only small_base works without an adapter")
    if adapter is not None and not (adapter / "adapter_model.safetensors").is_file():
        raise BundleError(f"there is no adapter in {settings.relative(adapter)}")
    found = adapter_hash(adapter) if adapter else None
    method = f"small_adapter:{found[:12]}" if found else "small_base"
    if method != saved["small_method"]:
        raise BundleError(f"{policy} was calibrated with {saved['small_method']}, not {method}")
    strong = policy == "cascade"
    if saved["strong_method"] != (f"strong:{settings.STRONG_MODEL}" if strong else None):
        raise BundleError(f"{policy} was calibrated with another strong model")
    version = load_policy().version
    if saved["policy_version"] != version:
        raise BundleError(f"{policy} was calibrated with {saved['policy_version']}")
    return Bundle(
        bundle_id=bundle_id, policy=policy,
        small_model=settings.SMALL_MODEL, small_revision=settings.SMALL_REVISION,
        small_method=method, adapter=settings.relative(adapter) if adapter else None,
        adapter_hash=found,
        strong_model=settings.STRONG_MODEL if strong else None,
        strong_revision=settings.STRONG_REVISION if strong else None,
        prompt_hashes={PROMPT: prompt_hash(PROMPT)},
        confidence=saved["kind"], threshold=saved["chosen"]["threshold"],
        calibration_hash=file_hash(settings.CALIBRATION_DIR / f"{policy}.json"),
        policy_version=version,
    )


def save_bundle(bundle: Bundle, folder: Path | None = None) -> Path:
    path = (folder or settings.BUNDLES_DIR) / f"{bundle.bundle_id}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(yaml.safe_dump(bundle.model_dump(), sort_keys=False))
    except FileExistsError as error:
        raise BundleError(f"{path.name} already exists and is never overwritten") from error
    return path


def load_bundle(bundle_id: str, folder: Path | None = None) -> Bundle:
    """Read a bundle and compare all of it with the files it names."""
    path = (folder or settings.BUNDLES_DIR) / f"{bundle_id}.yaml"
    if not path.is_file():
        raise BundleError(f"there is no bundle {bundle_id}")
    bundle = Bundle.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    now = describe(
        bundle_id, bundle.policy, settings.resolve(bundle.adapter) if bundle.adapter else None
    )
    wrong = [n for n, v in bundle.model_dump().items() if v != getattr(now, n)]
    if wrong:
        raise BundleError(f"{bundle_id} does not match its files: {', '.join(wrong)}")
    return bundle


class Active(Model):
    stable: str
    candidate: str | None = None
    mode: Mode = "off"
    share: float = Field(default=0.0, ge=0.0, le=1.0)
    previous: str | None = None  # the stable bundle before this one, for a rollback

    @model_validator(mode="after")
    def _consistent(self) -> "Active":
        if (self.mode == "off") != (self.candidate is None):
            raise ValueError("a mode needs a candidate, and a candidate needs a mode")
        return self

    def ids(self) -> set[str]:
        return {self.stable} | ({self.candidate} if self.candidate else set())

    def choose(self, claim_id: str) -> str:
        """The bundle that decides a claim. The same claim always gets the same answer."""
        if self.mode == "partial" and self.candidate:
            place = int(hashlib.sha256(claim_id.encode()).hexdigest()[:8], 16) / 2**32
            if place < self.share:
                return self.candidate
        return self.stable


def load_active(folder: Path | None = None) -> Active:
    path = (folder or settings.BUNDLES_DIR) / "active.json"
    if not path.is_file():
        raise BundleError("no bundle is active")
    return Active.model_validate_json(path.read_text(encoding="utf-8"))


def save_active(active: Active, folder: Path | None = None) -> None:
    """Moved into place, so the service never reads half a file."""
    path = (folder or settings.BUNDLES_DIR) / "active.json"
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text(json.dumps(active.model_dump(), indent=1) + "\n", encoding="utf-8",
                          newline="\n")
    os.replace(unfinished, path)


# Releases


class Check(Model):
    made_at: str
    stable: str
    stable_digest: str
    candidate: str
    candidate_digest: str
    gate_hash: str
    passed: bool
    reasons: list[str]
    wrong_payments: dict[str, str]  # per bundle, wrong / automatic payments


def _check_path(stable: Bundle, candidate: Bundle, folder: Path | None) -> Path:
    name = f"{stable.digest()[:16]}_{candidate.digest()[:16]}.json"
    return (folder or settings.RELEASES_DIR) / name


def release_check(
    candidate_id: str, bundles: Path | None = None, releases: Path | None = None
) -> Check:
    """Replay the validation claims with both bundles and ask the EvalForge gate."""
    from evalforge.envinfo import collect_code, collect_env
    from evalforge.gate import evaluate_policy
    from evalforge.gate import load_policy as load_gate
    from evalforge.hashing import hash_obj
    from evalforge.schema import ScoredItem, ScoreRun

    from claimgate.route.replay import release_rows

    stable = load_bundle(load_active(bundles).stable, bundles)
    candidate = load_bundle(candidate_id, bundles)
    if stable.bundle_id == candidate.bundle_id:
        raise BundleError(f"{candidate_id} is already the stable bundle")
    made_at, code, env = datetime.now(UTC).isoformat(timespec="seconds"), collect_code(), collect_env()
    if code.dirty:
        raise BundleError("commit your changes first, so the check belongs to known code")
    runs, wrong = [], {}
    for bundle in (stable, candidate):
        rows, dataset = release_rows(
            bundle.small_method, bundle.strong_model is not None, bundle.threshold,
            bundle.confidence,
        )
        names = sorted(rows[0].metrics)
        runs.append(ScoreRun(
            run_id=f"{bundle.bundle_id}-{bundle.digest()[:12]}", created_at=made_at,
            name=bundle.bundle_id, config=bundle.model_dump(), config_hash=hash_obj(bundle.model_dump()),
            dataset_hash=dataset, code=code, env=env,
            items=[ScoredItem(item_id=r.claim_id, category=r.category, group=r.receipt_id,
                              metrics=r.metrics) for r in rows],
            aggregate={n: sum(r.metrics[n] for r in rows) / len(rows) for n in names},
        ))
        paid = sum(r.metrics["automatic_payment"] for r in rows)
        wrong[bundle.bundle_id] = f"{sum(r.metrics['wrong_payment'] for r in rows):.0f} / {paid:.0f}"
    passed, outcomes = evaluate_policy(load_gate(settings.RELEASE_GATE_PATH), runs[0], runs[1])
    result = Check(
        made_at=made_at, stable=stable.bundle_id, stable_digest=stable.digest(),
        candidate=candidate.bundle_id, candidate_digest=candidate.digest(),
        gate_hash=file_hash(settings.RELEASE_GATE_PATH), passed=passed,
        reasons=[("ok: " if o.passed else "FAILED: ") + o.reason for o in outcomes],
        wrong_payments=wrong,
    )
    path = _check_path(stable, candidate, releases)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(result.model_dump_json(indent=1) + "\n", encoding="utf-8", newline="\n")
    return result


def promote(
    candidate_id: str, mode: Literal["stable", "shadow", "partial"] = "stable", share: float = 0.0,
    bundles: Path | None = None, releases: Path | None = None,
) -> Active:
    """Needs a passing check made with exactly these two bundles and this gate."""
    active = load_active(bundles)
    stable, candidate = load_bundle(active.stable, bundles), load_bundle(candidate_id, bundles)
    if stable.bundle_id == candidate.bundle_id:
        raise BundleError(f"{candidate_id} is already the stable bundle")
    path = _check_path(stable, candidate, releases)
    if not path.is_file():
        raise BundleError(f"{candidate_id} has not been checked against {stable.bundle_id}")
    check = Check.model_validate_json(path.read_text(encoding="utf-8"))
    if (check.stable_digest, check.candidate_digest, check.gate_hash) != (
        stable.digest(), candidate.digest(), file_hash(settings.RELEASE_GATE_PATH)
    ):
        raise BundleError("the check belongs to other bundles or another gate")
    if not check.passed:
        raise BundleError(f"{candidate_id} failed its check against {stable.bundle_id}")
    if (mode == "partial") != (share > 0):
        raise BundleError("a share belongs to a partial release, and must be above 0")
    if mode == "stable":
        after = Active(stable=candidate_id, previous=active.stable)
    else:
        after = Active(stable=active.stable, previous=active.previous, candidate=candidate_id,
                       mode=mode, share=share)
    save_active(after, bundles)
    return after


def rollback(bundles: Path | None = None) -> Active:
    """Withdraw the candidate if there is one, else return to the previous stable bundle."""
    active = load_active(bundles)
    if active.candidate is not None:
        after = Active(stable=active.stable, previous=active.previous)
    elif active.previous is not None:
        after = Active(stable=active.previous)
    else:
        raise BundleError("there is no earlier bundle to return to")
    load_bundle(after.stable, bundles)
    save_active(after, bundles)
    return after
