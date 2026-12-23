"""Turn the model's tool call into a query, or into an honest refusal.

The model calls one tool, `query_metric`, with a metric, dimensions, filters and a date
range. Everything it sends is checked here before any SQL runs.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from askcity.semantic import Layer, MetricQuery


@dataclass(frozen=True)
class Refusal:
    reason: str


def tool_schema(layer: Layer) -> dict[str, Any]:
    """The tool definition the model sees, generated from the semantic layer."""
    dims = sorted({d for t in layer.tables.values() for d in t["dimensions"]})
    return {
        "name": "query_metric",
        "description": "Answer a question with one metric from the city's data. Metrics: "
        + "; ".join(f"{k}: {v['description']}" for k, v in layer.metrics.items())
        + ". If no metric fits the question, call with metric 'none' and say why in reason.",
        "input_schema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": [*layer.metrics, "none"]},
                "dimensions": {"type": "array", "items": {"type": "string", "enum": dims}},
                "filters": {"type": "object", "additionalProperties": {"type": "string"}},
                "start": {"type": "string", "description": "YYYY-MM-DD, inclusive"},
                "end": {"type": "string", "description": "YYYY-MM-DD, exclusive"},
                "reason": {"type": "string"},
            },
            "required": ["metric"],
        },
    }


def plan(
    args: dict[str, Any], layer: Layer, coverage: dict[str, tuple[date, date]]
) -> MetricQuery | Refusal:
    """`coverage` is each table's first and last date in the data."""
    # TODO 3: refuse for metric 'none' (with the model's reason), an unknown metric,
    raise NotImplementedError("TODO 3")
