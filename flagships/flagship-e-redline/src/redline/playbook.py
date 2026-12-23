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
    # TODO 2: the four rule shapes from Lesson 2; needs_review when the playbook has no
    raise NotImplementedError("TODO 2")
