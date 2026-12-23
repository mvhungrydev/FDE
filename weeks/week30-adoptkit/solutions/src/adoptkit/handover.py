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
    # somewhere in the README; no TODO or TBD left in any required file
    problems = []
    readme = ""
    for name, needed in REQUIRED_DOCS.items():
        path = root / name
        if not path.exists():
            problems.append(f"{name}: missing")
            continue
        text = path.read_text()
        if name == "README.md":
            readme = text
        found = headings(text)
        problems += [f"{name}: no '{h}' section" for h in needed if h not in found]
        if re.search(r"\b(TODO|TBD)\b", text):
            problems.append(f"{name}: still has TODO or TBD")
    problems += [
        f"README.md: command '{c}' is not documented"
        for c in commands
        if readme and c not in readme
    ]
    return problems


def check_demo(path: Path) -> list[str]:
    """The 10-minute portfolio demo plan (docs/demo-plan.yaml)."""
    segments = yaml.safe_load(path.read_text())["segments"]
    problems = []
    total = sum(s["minutes"] for s in segments)
    if total > 10:
        problems.append(f"{total:g} minutes; the demo is at most 10")
    if not segments or segments[0]["kind"] != "problem":
        problems.append("open with the customer's problem")
    if segments and segments[-1]["kind"] != "next":
        problems.append("end with what happens next")
    results = [s for s in segments if s["kind"] == "result"]
    if not any(re.search(r"\d", s["say"]) for s in results):
        problems.append("no result segment with a measured number")
    problems += [
        f"'{s['title']}' is {s['minutes']:g} minutes; keep segments to 4"
        for s in segments
        if s["minutes"] > 4
    ]
    return problems
