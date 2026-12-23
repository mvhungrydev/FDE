"""Checks that the customer can run the desk without you."""

from __future__ import annotations

import re
from pathlib import Path

import yaml  # noqa: F401 - used in TODO 5

REQUIRED_DOCS = {
    "README.md": ["What it does", "How to run it", "How to roll back", "Who to call"],
    "docs/handler-guide.md": [
        "The queue",
        "Deciding a claim",
        "When the desk is wrong",
        "Getting help",
    ],
    "docs/operations.md": ["Alerts", "Runbooks", "Changing thresholds", "Cost"],
}


def headings(text: str) -> list[str]:
    return [m[1].strip() for m in re.finditer(r"^#{2,3} (.+)$", text, re.MULTILINE)]


def check_docs(root: Path, commands: list[str]) -> list[str]:
    # TODO 4: each required file exists with its headings; every command is mentioned
    raise NotImplementedError("TODO 4")


def check_demo(path: Path) -> list[str]:
    """The 10-minute portfolio demo plan (docs/demo-plan.yaml)."""
    # TODO 5: the five rules from Lesson 4
    raise NotImplementedError("TODO 5")
