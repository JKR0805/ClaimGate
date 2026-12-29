"""One span per step, written as JSON lines.

Only the attributes listed here can be written. Notes, accounts, item names, images, keys and the
text of errors have no place in a trace, so a value under any other name is dropped.
"""

import json
import logging
import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from threading import Lock

from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor, SpanExporter, SpanExportResult

log = logging.getLogger(__name__)

ALLOWED = frozenset({
    "claim_id", "bundle", "model", "input_tokens", "output_tokens", "latency_ms", "score",
    "route", "rules", "outcome", "failure", "attempt", "error",
})
_PLAIN = re.compile(r"[\w./:,\-]{0,120}")
Value = str | int | float


class JsonLines(SpanExporter):
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path, self._lock = path, Lock()

    def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
        lines = [json.dumps({
            "step": s.name, "start_ns": s.start_time, "end_ns": s.end_time,
            **dict(s.attributes or {}),
        }) + "\n" for s in spans]
        with self._lock, self.path.open("a", encoding="utf-8", newline="\n") as f:
            f.writelines(lines)
        return SpanExportResult.SUCCESS


class Step:
    """Collects the attributes of one span."""

    def __init__(self) -> None:
        self.values: dict[str, Value] = {}

    def set(self, **values: Value | None) -> None:
        for name, value in values.items():
            if name not in ALLOWED:
                log.warning("dropped a trace attribute that is not on the list")
            elif isinstance(value, str) and not _PLAIN.fullmatch(value):
                self.values[name] = "removed"
            elif value is not None:
                self.values[name] = value


class Tracer:
    def __init__(self, exporter: SpanExporter) -> None:
        self._provider = TracerProvider()
        self._provider.add_span_processor(SimpleSpanProcessor(exporter))
        self._tracer = self._provider.get_tracer("claimgate")

    @contextmanager
    def step(self, name: str, **values: Value | None) -> Iterator[Step]:
        step = Step()
        step.set(**values)
        # OpenTelemetry would otherwise copy the error's text, which can hold receipt contents.
        with self._tracer.start_as_current_span(
            name, record_exception=False, set_status_on_exception=False
        ) as span:
            try:
                yield step
            except BaseException as error:
                step.set(error=type(error).__name__)
                raise
            finally:
                span.set_attributes(step.values)

    def close(self) -> None:
        self._provider.shutdown()
