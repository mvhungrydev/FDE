"""A security questionnaire, answered as data: every answer is checked before it ships.

Customers send spreadsheets of 50-300 questions. Keep the answers in a file under version
control, with evidence for every claim, and check them like code: no blanks, no "TBD",
no "yes" without evidence, no answer longer than a reviewer will read.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

MAX_WORDS = 120
PLACEHOLDERS = ("tbd", "todo", "xxx", "lorem")


@dataclass
class Answer:
    id: str
    area: str
    question: str
    answer: str = ""
    evidence: list[str] | None = None


def load(path: Path) -> list[Answer]:
    return [Answer(**raw) for raw in yaml.safe_load(path.read_text())["questions"]]


def check(answers: list[Answer], root: Path) -> list[str]:
    problems = []
    for a in answers:
        text = (a.answer or "").strip()
        if not text:
            problems.append(f"{a.id}: no answer")
            continue
        if any(p in text.lower() for p in PLACEHOLDERS):
            problems.append(f"{a.id}: placeholder text")
        if len(text.split()) > MAX_WORDS:
            problems.append(f"{a.id}: {len(text.split())} words (max {MAX_WORDS})")
        if text.lower().startswith("yes") and not a.evidence:
            problems.append(f"{a.id}: 'yes' with no evidence")
        for item in a.evidence or []:
            if not item.startswith("http") and not (root / item.split("::")[0]).exists():
                problems.append(f"{a.id}: evidence {item} not found")
    return problems
