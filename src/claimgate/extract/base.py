"""Shared interface for extraction methods, and a resumable runner."""

import logging
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import NamedTuple, Protocol

from claimgate import settings
from claimgate.schema import Extraction

log = logging.getLogger(__name__)

# These say nothing about the model, so a later run tries them again.
RETRY = ("timeout", "error")


class ImageRef(NamedTuple):
    receipt_id: str
    path: str
    sha256: str


class Extractor(Protocol):
    method: str

    def extract(self, image_path: Path) -> Extraction: ...


def failed(ref: ImageRef, method: str) -> Extraction:
    return Extraction(
        receipt_id=ref.receipt_id, image_sha256=ref.sha256, method=method, raw="",
        receipt=None, failure="error",
    )


def load_extractions(path: Path) -> dict[tuple[str, str], Extraction]:
    """Stored results by (method, image hash). The last line for a key wins."""
    if not path.is_file():
        return {}
    found = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            row = Extraction.model_validate_json(line)
        except ValueError:
            log.warning("skipping an unreadable line in %s", path.name)
            continue
        found[(row.method, row.image_sha256)] = row
    return found


def answers_by_name(files: Iterable[Path]) -> dict[str, dict[str, Extraction]]:
    """Stored answers by method and image name, for results made on several machines.

    Technical failures are left out, so they count as missing and never hide an answer.
    """
    found: dict[str, dict[str, Extraction]] = {}
    for path in files:
        for (method, _), row in load_extractions(path).items():
            if row.failure not in RETRY:
                found.setdefault(method, {})[row.receipt_id] = row
    return found


def pick_method(stored: Iterable[str], name: str) -> str | None:
    """The stored method called `name` or `name:version`, such as an adapter's hash."""
    found = [m for m in stored if m == name or m.startswith(f"{name}:")]
    if len(found) > 1:
        raise ValueError(f"several versions of {name} are stored: {', '.join(sorted(found))}")
    return found[0] if found else None


def run_all(
    extractor: Extractor,
    images: Iterable[ImageRef],
    out: Path,
    progress: Callable[[int, Extraction], None] | None = None,
) -> dict[str, Extraction]:
    """Extract each image once, saving after every one. Returns results by image hash."""
    out.parent.mkdir(parents=True, exist_ok=True)
    stored = load_extractions(out)
    results: dict[str, Extraction] = {}
    for number, ref in enumerate(images, start=1):
        done = stored.get((extractor.method, ref.sha256))
        if done is None or done.failure in RETRY:
            try:
                fresh = extractor.extract(settings.resolve(ref.path))
                done = fresh.model_copy(
                    update={"receipt_id": ref.receipt_id, "image_sha256": ref.sha256}
                )
            except Exception as error:  # noqa: BLE001 - one bad image must not stop the run
                log.warning("%s failed: %s", ref.receipt_id, type(error).__name__)
                done = failed(ref, extractor.method)
            with out.open("a", encoding="utf-8") as f:
                f.write(done.model_dump_json() + "\n")
            stored[(extractor.method, ref.sha256)] = done
        results[ref.sha256] = done
        if progress:
            progress(number, done)
    return results
