"""Compare each finding with the playbook's positions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from redline.extract import Finding

POSITIONS = ("preferred", "acceptable", "unacceptable", "needs_review")


@dataclass(frozen=True)
class Assessment:
    finding: Finding
    position: str
    reason: str
    fallback: str | None


def number_in(value: str | None) -> float | None:
    match = re.search(r"\d+(?:\.\d+)?", value or "")
    return float(match.group()) if match else None


def assess(f: Finding, playbook: dict[str, Any]) -> Assessment:
    # rule or the value is missing or unreadable
    rule = playbook.get(f.clause_type)
    if rule is None:
        return Assessment(f, "needs_review", "no playbook rule for this clause", None)
    fallback = " ".join(str(rule.get("fallback", "")).split()) or None
    if rule.get("never"):
        return Assessment(
            f, "unacceptable", f"the playbook never accepts {f.clause_type}", fallback
        )
    if "preferred" in rule:
        state = (f.value or "").strip()
        if not state:
            return Assessment(f, "needs_review", "no state found", fallback)
        if state in rule["preferred"]:
            return Assessment(f, "preferred", f"{state} is preferred", None)
        if state in rule.get("acceptable", []):
            return Assessment(f, "acceptable", f"{state} is acceptable", fallback)
        return Assessment(f, "unacceptable", f"{state} is not an accepted governing law", fallback)
    n = number_in(f.value)
    if n is None:
        return Assessment(f, "needs_review", f"no number of {rule['unit']} found", fallback)
    shown = f"{n:g} {rule['unit']}"
    if "preferred_at_least" in rule:
        if n >= rule["preferred_at_least"]:
            return Assessment(f, "preferred", f"{shown} meets the preferred minimum", None)
        if n >= rule["acceptable_at_least"]:
            return Assessment(
                f,
                "acceptable",
                f"{shown} is below the preferred {rule['preferred_at_least']}",
                fallback,
            )
        return Assessment(
            f,
            "unacceptable",
            f"{shown} is below the minimum {rule['acceptable_at_least']}",
            fallback,
        )
    if n <= rule["preferred_at_most"]:
        return Assessment(f, "preferred", f"{shown} meets the preferred maximum", None)
    if n <= rule["acceptable_at_most"]:
        return Assessment(
            f, "acceptable", f"{shown} is above the preferred {rule['preferred_at_most']}", fallback
        )
    return Assessment(
        f, "unacceptable", f"{shown} is above the maximum {rule['acceptable_at_most']}", fallback
    )
