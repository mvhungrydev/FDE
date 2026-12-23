"""Compile a metric question into SQL from the semantic layer.

Values from the question never go into the SQL text: they are bound as parameters.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml


class SemanticError(ValueError):
    pass


@dataclass(frozen=True)
class MetricQuery:
    metric: str
    dimensions: tuple[str, ...] = ()
    filters: dict[str, Any] = field(default_factory=dict)  # dimension -> value
    start: date | None = None  # inclusive
    end: date | None = None  # exclusive
    limit: int = 100


class Layer:
    def __init__(self, raw: dict[str, Any]):
        self.tables: dict[str, Any] = raw["tables"]
        self.metrics: dict[str, Any] = raw["metrics"]

    @classmethod
    def load(cls, path: Path) -> Layer:
        return cls(yaml.safe_load(path.read_text()))

    def compile(self, q: MetricQuery) -> tuple[str, list[Any]]:
        """SQL text and its parameters, in order."""
        # TODO 1: look up the metric and its table; check every dimension and filter is
        raise NotImplementedError("TODO 1")
