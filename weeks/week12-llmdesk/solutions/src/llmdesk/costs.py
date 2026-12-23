"""What every call costs, and a ledger that refuses to overspend.

Prices are US dollars per million tokens, from Anthropic's pricing page (checked
December 2026). Prices change: keep them in one table and date it.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PRICES_CHECKED = "2026-12-20"


@dataclass(frozen=True)
class Price:
    input: float
    output: float
    cache_write_5m: float
    cache_write_1h: float
    cache_read: float


# model -> list of (largest prompt in tokens this tier covers, price), smallest first.
PRICES: dict[str, list[tuple[int, Price]]] = {
    "claude-haiku-5-5": [
        (100_000, Price(0.10, 0.50, 0.125, 0.20, 0.01)),
        (10**9, Price(0.50, 2.50, 0.625, 1.00, 0.05)),
    ],
    "claude-sonnet-5-5": [(10**9, Price(2.00, 10.00, 2.50, 4.00, 0.10))],
    "claude-opus-5-5": [(10**9, Price(4.00, 20.00, 5.00, 8.00, 0.20))],
}


class UnknownModel(KeyError):
    pass


class BudgetExceeded(RuntimeError):
    pass


def _field(usage: Any, name: str) -> int:
    value = usage.get(name) if isinstance(usage, dict) else getattr(usage, name, None)
    return int(value or 0)


def prompt_tokens(usage: Any) -> int:
    """Everything the model read: uncached + written to cache + read from cache."""
    return sum(
        _field(usage, f)
        for f in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
    )


def price_for(model: str, prompt: int) -> Price:
    try:
        tiers = PRICES[model]
    except KeyError:
        raise UnknownModel(f"no price for {model!r}: add it to PRICES before using it") from None
    for limit, price in tiers:
        if prompt <= limit:
            return price
    return tiers[-1][1]


def cost(model: str, usage: Any) -> float:
    """Dollars for one response's usage (an SDK Usage object or a plain dict)."""
    price = price_for(model, prompt_tokens(usage))
    creation = getattr(usage, "cache_creation", None)
    if isinstance(usage, dict):
        creation = usage.get("cache_creation")
    one_hour = _field(creation, "ephemeral_1h_input_tokens") if creation else 0
    five_min = _field(usage, "cache_creation_input_tokens") - one_hour
    dollars = (
        _field(usage, "input_tokens") * price.input
        + five_min * price.cache_write_5m
        + one_hour * price.cache_write_1h
        + _field(usage, "cache_read_input_tokens") * price.cache_read
        + _field(usage, "output_tokens") * price.output
    )
    return dollars / 1_000_000


def worst_case(model: str, prompt: int, max_tokens: int) -> float:
    """The most a call can cost: every prompt token uncached, every output token used."""
    price = price_for(model, prompt)
    return (prompt * price.input + max_tokens * price.output) / 1_000_000


class Ledger:
    """Every call's cost, in SQLite, with a daily budget checked BEFORE each call."""

    def __init__(self, path: str | Path = ":memory:", daily_budget: float = 2.00) -> None:
        self.daily_budget = daily_budget
        self.con = sqlite3.connect(str(path))
        self.con.execute(
            "CREATE TABLE IF NOT EXISTS calls (at REAL, day TEXT, model TEXT, purpose TEXT, "
            "input INTEGER, cache_write INTEGER, cache_read INTEGER, output INTEGER, "
            "cost REAL, seconds REAL)"
        )
        self.con.commit()

    def spent_today(self) -> float:
        row = self.con.execute(
            "SELECT coalesce(sum(cost), 0) FROM calls WHERE day = date('now')"
        ).fetchone()
        return float(row[0])

    def check(self, estimate: float) -> None:
        spent = self.spent_today()
        if spent + estimate > self.daily_budget:
            raise BudgetExceeded(
                f"would spend up to ${estimate:.4f}; ${spent:.4f} of "
                f"${self.daily_budget:.2f} already spent today"
            )

    def record(self, model: str, usage: Any, purpose: str, seconds: float) -> float:
        dollars = cost(model, usage)
        self.con.execute(
            "INSERT INTO calls VALUES (?, date('now'), ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                time.time(),
                model,
                purpose,
                _field(usage, "input_tokens"),
                _field(usage, "cache_creation_input_tokens"),
                _field(usage, "cache_read_input_tokens"),
                _field(usage, "output_tokens"),
                dollars,
                seconds,
            ],
        )
        self.con.commit()
        return dollars

    def summary(self) -> list[dict[str, Any]]:
        cur = self.con.execute(
            "SELECT day, model, purpose, count(*) AS calls, sum(input) AS input, "
            "sum(cache_write) AS cache_write, sum(cache_read) AS cache_read, "
            "sum(output) AS output, round(sum(cost), 5) AS cost, "
            "round(avg(seconds), 2) AS avg_seconds "
            "FROM calls GROUP BY 1, 2, 3 ORDER BY 1 DESC, 2, 3"
        )
        names = [d[0] for d in cur.description]
        return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]
