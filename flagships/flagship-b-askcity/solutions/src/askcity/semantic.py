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
        # allowed; SELECT dims AS names, expr AS metric; WHERE (metric where, filters as ?,
        # time range as ?); GROUP BY and ORDER BY the dims (or metric DESC if none); LIMIT
        if q.metric not in self.metrics:
            raise SemanticError(f"unknown metric {q.metric!r}")
        metric = self.metrics[q.metric]
        table = self.tables[metric["table"]]
        dims = table["dimensions"]
        for name in [*q.dimensions, *q.filters]:
            if name not in dims:
                raise SemanticError(
                    f"{q.metric} cannot be broken down by {name!r}; try one of {sorted(dims)}"
                )
        select = [f"{dims[d]} AS {d}" for d in q.dimensions] + [f"{metric['expr']} AS {q.metric}"]
        where, params = [], []
        if metric.get("where"):
            where.append(metric["where"])
        for name, value in q.filters.items():
            where.append(f"{dims[name]} = ?")
            params.append(value)
        if q.start:
            where.append(f"{table['time']} >= ?")
            params.append(q.start)
        if q.end:
            where.append(f"{table['time']} < ?")
            params.append(q.end)
        sql = f"SELECT {', '.join(select)} FROM {metric['table']}"
        if where:
            sql += " WHERE " + " AND ".join(where)
        if q.dimensions:
            names = ", ".join(q.dimensions)
            sql += f" GROUP BY {names} ORDER BY {names}"
        sql += f" LIMIT {int(q.limit)}"
        return sql, params
