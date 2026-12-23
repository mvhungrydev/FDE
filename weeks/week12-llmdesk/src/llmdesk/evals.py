"""A first eval: run a classifier over hand-labelled tickets and score it.

Week 16 is all about evals. This one is the minimum you should never ship without:
a fixed set of cases, accuracy per field, a confusion table, cost and latency, and
the list of misses, so a prompt change is a measured decision, not a vibe.
"""

from __future__ import annotations

import json
import statistics  # noqa: F401 - used in TODO 7
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from llmdesk.triage import Classification


@dataclass(frozen=True)
class Case:
    id: str
    text: str
    topic: str
    priority: str


@dataclass
class Report:
    n: int
    topic_accuracy: float
    priority_accuracy: float
    invalid: int
    cost: float
    p50_seconds: float
    p95_seconds: float
    confusion: Counter = field(default_factory=Counter)  # (expected, predicted) -> count
    misses: list[tuple[str, str, str]] = field(default_factory=list)  # id, field, detail


def load_cases(path: str | Path) -> list[Case]:
    with open(path, encoding="utf-8") as handle:
        return [Case(**json.loads(line)) for line in handle if line.strip()]


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, round(q * (len(ordered) - 1)))]


def run_eval(cases: list[Case], classify: Callable[[str], Classification]) -> Report:
    # TODO 7: classify every case; accuracies, invalid, confusion, cost, p50/p95, misses
    raise NotImplementedError("TODO 7")


def format_report(name: str, report: Report) -> str:
    lines = [
        f"== {name}: {report.n} cases",
        f"topic accuracy     {report.topic_accuracy:6.1%}",
        f"priority accuracy  {report.priority_accuracy:6.1%}",
        f"invalid replies    {report.invalid:6d}",
        f"cost               ${report.cost:.5f}",
        f"latency p50 / p95  {report.p50_seconds:.2f}s / {report.p95_seconds:.2f}s",
    ]
    wrong = [(pair, n) for pair, n in report.confusion.most_common() if pair[0] != pair[1]]
    if wrong:
        lines.append("topic confusions:  " + ", ".join(f"{e}->{p} x{n}" for (e, p), n in wrong))
    lines += [f"  miss {cid} {fld}: {detail}" for cid, fld, detail in report.misses]
    return "\n".join(lines)
