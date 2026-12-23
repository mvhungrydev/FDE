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
    problems = []
    found = sections(text)
    order = [s for s in found if s in SECTIONS]
    missing = [s for s in SECTIONS if s not in found]
    if missing:
        problems.append(f"missing sections: {', '.join(missing)}")
    elif order != list(SECTIONS):
        problems.append("sections are out of order")
    words = len(re.findall(r"\b\w[\w'-]*\b", text))
    if words > MAX_WORDS:
        problems.append(f"{words} words; one page is at most {MAX_WORDS}")
    body = found.get("Success metrics", "")
    for metric in metrics:
        if metric.name.lower() not in body.lower():
            problems.append(f"success metrics section does not mention {metric.name}")
    weeks = [int(w) for w in WEEKS.findall(found.get("First version", ""))]
    if not weeks:
        problems.append("first version has no length in weeks")
    elif max(weeks) > MAX_WEEKS:
        problems.append(f"first version takes {max(weeks)} weeks; keep it to {MAX_WEEKS}")
    if not found.get("Not in scope", "").strip():
        problems.append("nothing is out of scope; say what the first version will not do")
    lowered = text.lower()
    problems += [f"vague word: {w}" for w in VAGUE if w in lowered]
    return problems
