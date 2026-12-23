"""Run a planned query and return an answer that shows its working."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

import duckdb

from askcity.plan import Refusal, plan
from askcity.semantic import Layer, SemanticError


@dataclass
class Answer:
    question: str
    sql: str | None = None
    params: list[Any] | None = None
    columns: list[str] | None = None
    rows: list[tuple] | None = None
    definition: str | None = None
    refusal: str | None = None


def coverage(con: duckdb.DuckDBPyConnection, layer: Layer) -> dict[str, tuple[date, date]]:
    out = {}
    for name, table in layer.tables.items():
        first, last = con.execute(
            f"SELECT min({table['time']}), max({table['time']}) FROM {name}"
        ).fetchone()
        out[name] = (first, last)
    return out


def answer(
    question: str, args: dict[str, Any], con: duckdb.DuckDBPyConnection, layer: Layer
) -> Answer:
    planned = plan(args, layer, coverage(con, layer))
    if isinstance(planned, Refusal):
        return Answer(question, refusal=planned.reason)
    try:
        sql, params = layer.compile(planned)
    except SemanticError as error:
        return Answer(question, refusal=str(error))
    cursor = con.execute(sql, params)
    columns = [d[0] for d in cursor.description]
    return Answer(
        question,
        sql,
        params,
        columns,
        cursor.fetchall(),
        layer.metrics[planned.metric]["description"],
    )
