"""Tracing: a span for every step, so you can see where a ticket's time and money went.

The shape follows OpenTelemetry (traces made of nested spans with attributes), so moving
to real OpenTelemetry in Phase 4 changes the exporter, not your code's structure.
"""

from __future__ import annotations

import json
import time
import uuid  # noqa: F401 - used in TODO 4
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field  # noqa: F401 - asdict in TODO 4
from pathlib import Path
from statistics import quantiles
from typing import Any


@dataclass
class Span:
    trace_id: str
    span_id: str
    parent_id: str | None
    name: str
    start: float  # wall clock, seconds since the epoch
    duration_ms: float = 0.0
    status: str = "ok"  # ok | error
    attributes: dict[str, Any] = field(default_factory=dict)


_current: ContextVar[Span | None] = ContextVar("current_span", default=None)


class Tracer:
    def __init__(
        self,
        sink: Path | None = None,
        clock: Callable[[], float] = time.perf_counter,
        wall: Callable[[], float] = time.time,
    ) -> None:
        self.sink, self.clock, self.wall = sink, clock, wall
        self.spans: list[Span] = []

    @contextmanager
    def span(self, name: str, **attributes: Any) -> Iterator[Span]:
        """A child of the current span, or a new trace when there is none."""
        parent = _current.get()
        span = Span(
            trace_id=parent.trace_id if parent else uuid.uuid4().hex[:16],
            span_id=uuid.uuid4().hex[:8],
            parent_id=parent.span_id if parent else None,
            name=name,
            start=self.wall(),
            attributes=dict(attributes),
        )
        token = _current.set(span)
        started = self.clock()
        try:
            yield span
        except Exception as exc:
            span.status = "error"
            span.attributes["error"] = f"{type(exc).__name__}: {exc}"[:200]
            raise
        finally:
            span.duration_ms = round((self.clock() - started) * 1000, 3)
            _current.reset(token)
            self.spans.append(span)
            if self.sink is not None:
                with self.sink.open("a") as out:
                    out.write(json.dumps(asdict(span)) + "\n")


def latency_summary(spans: list[Span]) -> dict[str, dict[str, float]]:
    """Per span name: count, p50, p95 and max duration in ms."""
    by_name: dict[str, list[float]] = {}
    for span in spans:
        by_name.setdefault(span.name, []).append(span.duration_ms)
    summary = {}
    for name, values in sorted(by_name.items()):
        values.sort()
        if len(values) >= 2:
            cuts = quantiles(values, n=100, method="inclusive")
            p50, p95 = cuts[49], cuts[94]
        else:
            p50 = p95 = values[0]
        summary[name] = {
            "count": len(values),
            "p50": round(p50, 3),
            "p95": round(p95, 3),
            "max": round(values[-1], 3),
        }
    return summary


def load_spans(path: Path) -> list[Span]:
    return [Span(**json.loads(line)) for line in path.read_text().splitlines() if line]
