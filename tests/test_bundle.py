import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from evalforge.schema import CodeInfo

from claimgate import settings
from claimgate.errors import BundleError
from claimgate.route import calibrate, replay
from claimgate.route.replay import ReleaseRow
from claimgate.serve.bundle import (
    Active,
    describe,
    load_active,
    load_bundle,
    promote,
    release_check,
    rollback,
    save_active,
    save_bundle,
)
from claimgate.train.train import adapter_hash


@pytest.fixture
def place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two calibrated bundles, `base` (stable) and `new`, with a small fake adapter."""
    adapter = tmp_path / "adapter"
    adapter.mkdir()
    (adapter / "adapter_model.safetensors").write_bytes(b"weights")
    folder = tmp_path / "calibration"
    folder.mkdir()
    for policy, method in (("small_base", "small_base"),
                           ("small_adapter", f"small_adapter:{adapter_hash(adapter)[:12]}")):
        about = {"policy": policy, "small_method": method, "strong_method": None, "kind": "min",
                 "policy_version": "policy-v1"}
        order = folder / f"{policy}.order.json"
        order.write_text(json.dumps(about))
        (folder / f"{policy}.json").write_text(json.dumps(
            about | {"order_file_sha256": calibrate._sha256(order), "chosen": {"threshold": 0.5}}))
    monkeypatch.setattr(settings, "CALIBRATION_DIR", folder)
    save_bundle(describe("base", "small_base"), tmp_path)
    save_bundle(describe("new", "small_adapter", adapter), tmp_path)
    save_active(Active(stable="base"), tmp_path)
    return tmp_path


def change(path: Path, **values: Any) -> None:
    path.write_text(yaml.safe_dump(yaml.safe_load(path.read_text()) | values))


def test_a_bundle_that_matches_its_files_loads(place: Path) -> None:
    bundle = load_bundle("new", place)
    assert bundle.threshold == 0.5 and bundle.small_method.startswith("small_adapter:")
    with pytest.raises(BundleError, match="never overwritten"):
        save_bundle(bundle, place)


@pytest.mark.parametrize("values", [
    {"threshold": 0.1}, {"adapter_hash": "0" * 64}, {"prompt_hashes": {"extract_v1": "x"}},
    {"calibration_hash": "x"}, {"policy_version": "policy-v0"}, {"confidence": "first"},
    {"small_revision": "other"}, {"strong_model": "other"}, {"bundle_id": "other"},
])
def test_a_changed_bundle_is_refused(place: Path, values: dict[str, Any]) -> None:
    change(place / "new.yaml", **values)
    with pytest.raises(BundleError, match="does not match"):
        load_bundle("new", place)


def test_changed_files_are_refused(place: Path) -> None:
    (place / "adapter" / "adapter_model.safetensors").write_bytes(b"other weights")
    with pytest.raises(BundleError, match="calibrated with"):
        load_bundle("new", place)
    (place / "adapter" / "adapter_model.safetensors").unlink()
    with pytest.raises(BundleError, match="no adapter"):
        load_bundle("new", place)
    path = settings.CALIBRATION_DIR / "small_base.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"receipts": 1}))
    with pytest.raises(BundleError, match="calibration_hash"):
        load_bundle("base", place)


def test_a_claim_always_gets_the_same_bundle() -> None:
    ids = [f"CLM-{i}" for i in range(2000)]
    active = Active(stable="a", candidate="b", mode="partial", share=0.25)
    chosen = [active.choose(i) for i in ids]
    assert chosen == [active.choose(i) for i in ids]
    assert 0.2 < chosen.count("b") / len(ids) < 0.3
    more = active.model_copy(update={"share": 0.5})
    assert all(more.choose(i) == "b" for i, c in zip(ids, chosen, strict=True) if c == "b")
    shadow = Active(stable="a", candidate="b", mode="shadow")
    assert {shadow.choose(i) for i in ids} == {"a"}
    with pytest.raises(ValueError):
        Active(stable="a", mode="partial", share=0.5)


def rows(paid: int, wrong: int = 0) -> list[ReleaseRow]:
    """80 receipts with a valid and an invalid claim each."""
    found = []
    for i in range(80):
        found.append(ReleaseRow(f"v{i}", f"r{i}", "valid", {
            "wrong_payment": 0.0, "correct": float(i < paid), "automatic_payment": float(i < paid)}))
        found.append(ReleaseRow(f"i{i}", f"r{i}", "invalid", {
            "wrong_payment": float(i < wrong), "correct": 0.0,
            "automatic_payment": float(i < wrong)}))
    return found


def run_check(place: Path, monkeypatch: pytest.MonkeyPatch, stable: Any, new: Any,
              dirty: bool = False) -> Any:
    def answer(method: str, *_: Any) -> tuple[list[ReleaseRow], str]:
        return (stable if method == "small_base" else new), "claims"

    monkeypatch.setattr(replay, "release_rows", answer)
    monkeypatch.setattr("evalforge.envinfo.collect_code",
                        lambda: CodeInfo(commit="c", dirty=dirty))
    return release_check("new", place, place / "releases")


def test_promotion_needs_a_passing_check_of_these_very_bundles(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def go(**k: Any) -> Active:
        return promote("new", bundles=place, releases=place / "releases", **k)

    with pytest.raises(BundleError, match="not been checked"):
        go()
    assert not run_check(place, monkeypatch, rows(50), rows(30)).passed  # pays fewer valid claims
    with pytest.raises(BundleError, match="failed its check"):
        go()
    assert run_check(place, monkeypatch, rows(30), rows(50)).passed
    assert go(mode="shadow").stable == "base"
    with pytest.raises(BundleError, match="share"):
        go(mode="partial")
    assert go(mode="partial", share=0.1).choose("x") in ("base", "new")
    assert go().stable == "new"
    assert load_active(place) == Active(stable="new", previous="base")


def test_a_check_does_not_carry_over_to_another_gate(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run_check(place, monkeypatch, rows(30), rows(50))
    gate = place / "gate.yaml"
    gate.write_text(settings.RELEASE_GATE_PATH.read_text() + "\n# changed\n")
    monkeypatch.setattr(settings, "RELEASE_GATE_PATH", gate)
    with pytest.raises(BundleError, match="another gate"):
        promote("new", bundles=place, releases=place / "releases")


def test_one_more_wrong_payment_is_enough_to_block(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    result = run_check(place, monkeypatch, rows(30), rows(60, wrong=1))
    assert not result.passed and result.wrong_payments == {"base": "0 / 30", "new": "1 / 61"}


def test_a_check_needs_committed_code(place: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(BundleError, match="commit"):
        run_check(place, monkeypatch, rows(30), rows(50), dirty=True)


def test_rollback(place: Path) -> None:
    with pytest.raises(BundleError, match="no earlier"):
        rollback(place)
    save_active(Active(stable="new", previous="base", candidate="base", mode="shadow"), place)
    assert rollback(place) == Active(stable="new", previous="base")  # first the candidate goes
    assert rollback(place) == Active(stable="base") == load_active(place)
