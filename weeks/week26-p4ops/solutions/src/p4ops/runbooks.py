"""Runbooks are checked like code: every alert has one, every runbook has the sections an
on-call engineer needs, and every script it tells you to run exists.

A runbook is markdown with front matter:

    ---
    alerts: [p3-error-budget-fast-burn]
    severity: page
    owner: p3-oncall
    reviewed: 2026-12-21
    ---
    ## Symptoms ... ## Impact ... ## Diagnose ... ## Mitigate ... ## Verify ... ## Escalate
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

SECTIONS = ("Symptoms", "Impact", "Diagnose", "Mitigate", "Verify", "Escalate")
SCRIPT = re.compile(r"(?:^|\s)((?:scripts|tools)/[\w./-]+)")
MAX_AGE_DAYS = 180


@dataclass
class Runbook:
    path: Path
    alerts: list[str]
    severity: str
    owner: str
    reviewed: date
    sections: list[str]
    text: str


def load(path: Path) -> Runbook:
    front, body = path.read_text().split("\n---\n", 1)
    meta = yaml.safe_load(front.removeprefix("---\n"))
    sections = re.findall(r"^## (.+?)\s*$", body, flags=re.MULTILINE)
    return Runbook(
        path,
        list(meta.get("alerts", [])),
        meta.get("severity", ""),
        meta.get("owner", ""),
        meta.get("reviewed"),
        sections,
        body,
    )


def check(folder: Path, alerts: list[str], root: Path, today: date) -> list[str]:
    """Every problem across the runbooks folder. Empty = ready for on-call."""
    # days; scripts mentioned must exist; every alert covered once; no unknown alerts
    problems: list[str] = []
    covered: dict[str, str] = {}
    for path in sorted(folder.glob("*.md")):
        book = load(path)
        name = path.name
        present = [s for s in book.sections if s in SECTIONS]
        if present != list(SECTIONS):
            missing = [s for s in SECTIONS if s not in book.sections]
            problems.append(f"{name}: sections {missing or 'out of order'}")
        if not book.owner or book.severity not in ("page", "ticket"):
            problems.append(f"{name}: needs an owner and severity page|ticket")
        if not isinstance(book.reviewed, date) or (today - book.reviewed).days > MAX_AGE_DAYS:
            problems.append(f"{name}: not reviewed in the last {MAX_AGE_DAYS} days")
        for script in sorted(set(SCRIPT.findall(book.text))):
            if not (root / script).exists():
                problems.append(f"{name}: refers to {script}, which does not exist")
        for alert in book.alerts:
            if alert not in alerts:
                problems.append(f"{name}: covers unknown alert {alert}")
            elif alert in covered:
                problems.append(f"{name}: {alert} is already covered by {covered[alert]}")
            else:
                covered[alert] = name
    problems += [f"no runbook for alert {a}" for a in alerts if a not in covered]
    return problems
