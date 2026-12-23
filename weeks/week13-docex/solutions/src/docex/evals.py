"""Field-level evaluation of extraction against hand-made labels.

Decide HOW each field is scored before you look at any results:
- exact:   ids, dates, booleans, enums, counts  ("SF-240117" == "SF-240117")
- number:  weights and money, within 1%          (485.02 vs 485.0 is right)
- fuzzy:   names and addresses, 90% similar        ("Bayou Coffee Co." vs "Bayou Coffee")
- count:   free-text lists: only the length counts (wording is judged in Week 16)
- skip:    free-text summaries
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rapidfuzz import fuzz  # noqa: F401 - used in TODO 7

from docex.extract import Extraction

POLICY = {
    "number": {"weight_lb", "total_weight_lb", "claimed_amount_usd"},
    "fuzzy": {
        "name",
        "street",
        "city",
        "carrier",
        "description",
        "special_instructions",
        "claimant_company",
        "contact_name",
    },
    "count": {"damaged_items"},
    "skip": {"damage_description"},
}


def policy_for(leaf: str) -> str:
    for name, fields in POLICY.items():
        if leaf in fields:
            return name
    return "exact"


def flatten(data: Any, prefix: str = "") -> dict[str, Any]:
    """{'shipper': {'city': 'Austin'}, 'items': [{'pieces': 4}]} ->
    {'shipper.city': 'Austin', 'items.count': 1, 'items[0].pieces': 4}"""
    out: dict[str, Any] = {}
    if isinstance(data, dict):
        for key, value in data.items():
            out.update(flatten(value, f"{prefix}{key}."))
    elif isinstance(data, list) and data and isinstance(data[0], dict):
        out[f"{prefix}count"] = len(data)
        for i, value in enumerate(data):
            out.update(flatten(value, f"{prefix[:-1]}[{i}]."))
    else:
        out[prefix[:-1]] = data
    return out


def same(leaf: str, expected: Any, got: Any) -> bool | None:
    """True/False for a scored field; None when the policy says skip."""
    policy = policy_for(leaf)
    if policy == "skip":
        return None
    if policy == "count":
        return len(expected or []) == len(got or [])
    if expected is None or got is None:
        return expected is None and got is None
    if policy == "number":
        return abs(float(got) - float(expected)) <= 0.01 * max(abs(float(expected)), 1.0)
    if policy == "fuzzy":
        return fuzz.token_sort_ratio(str(expected).lower(), str(got).lower()) >= 90
    return str(expected).strip().lower() == str(got).strip().lower()


@dataclass
class Report:
    docs: int = 0
    fields_scored: int = 0
    fields_right: int = 0
    perfect_docs: int = 0
    outcome_right: int = 0
    invented: int = 0  # expected null, got a value: the costly mistake
    missed: int = 0  # expected a value, got null
    cost: float = 0.0
    attempts: Counter = field(default_factory=Counter)
    by_field: dict[str, list[bool]] = field(default_factory=lambda: defaultdict(list))
    misses: list[str] = field(default_factory=list)

    @property
    def field_accuracy(self) -> float:
        return self.fields_right / self.fields_scored if self.fields_scored else 0.0


def load_labels(folder: str | Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text()) for p in sorted(Path(folder).glob("*.json"))]


def score(labels: list[dict[str, Any]], run: Callable[[dict[str, Any]], Extraction]) -> Report:
    report = Report()
    for label in labels:
        result = run(label)
        report.docs += 1
        report.cost += result.cost
        report.attempts[result.attempts] += 1
        report.outcome_right += result.status == label["outcome"]
        if result.status != label["outcome"]:
            report.misses.append(
                f"{label['doc']}: outcome {result.status}, expected "
                f"{label['outcome']} ({'; '.join(result.reasons)[:120]})"
            )
        expected = flatten(label["expected"])
        got = flatten(result.data() or {})
        perfect = True
        for path, want in expected.items():
            leaf = path.rsplit(".", 1)[-1]
            ok = same(leaf, want, got.get(path))
            if ok is None:
                continue
            report.fields_scored += 1
            report.fields_right += ok
            report.by_field[_group(path)].append(ok)
            if not ok:
                perfect = False
                have = got.get(path)
                if want is None and have is not None:
                    report.invented += 1
                elif want is not None and have is None:
                    report.missed += 1
                report.misses.append(f"{label['doc']}: {path} expected {want!r}, got {have!r}")
        report.perfect_docs += perfect
    return report


def _group(path: str) -> str:
    """items[3].weight_lb -> items[].weight_lb, so fields group across rows."""
    import re

    return re.sub(r"\[\d+\]", "[]", path)


def format_report(name: str, r: Report) -> str:
    lines = [
        f"== {name}: {r.docs} documents",
        f"field accuracy   {r.field_accuracy:6.1%}  ({r.fields_right}/{r.fields_scored})",
        f"perfect docs     {r.perfect_docs}/{r.docs}",
        f"right outcome    {r.outcome_right}/{r.docs}  (ok vs review)",
        f"invented values  {r.invented}    missed values {r.missed}",
        f"attempts         {dict(sorted(r.attempts.items()))}",
        f"cost             ${r.cost:.4f}",
    ]
    weak = sorted(((sum(v) / len(v), k) for k, v in r.by_field.items() if not all(v)))
    if weak:
        lines.append("weakest fields   " + ", ".join(f"{k} {a:.0%}" for a, k in weak[:6]))
    lines += [f"  miss {m}" for m in r.misses]
    return "\n".join(lines)
