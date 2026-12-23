"""The one-page proposal, checked before it goes to the customer."""

from __future__ import annotations

import re

from scopekit.metrics import Metric

SECTIONS = (
    "Problem",
    "Who it is for",
    "Success metrics",
    "First version",
    "Not in scope",
    "Risks and assumptions",
    "Plan and cost",
    "What we need from you",
)
MAX_WORDS = 650
MAX_WEEKS = 6
WEEKS = re.compile(r"(\d+)\s+weeks?\b", re.IGNORECASE)
VAGUE = (
    "seamless",
    "leverage",
    "revolutionize",
    "cutting-edge",
    "best-in-class",
    "ai-powered",
    "synergy",
    "world-class",
)


def sections(text: str) -> dict[str, str]:
    parts: dict[str, str] = {}
    current = None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            parts[current] = ""
        elif current:
            parts[current] += line + "\n"
    return parts


def check(text: str, metrics: list[Metric]) -> list[str]:
    # TODO 5: the six proposal rules from Lesson 4
    raise NotImplementedError("TODO 5")
