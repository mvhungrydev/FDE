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
    # TODO 3: required sections in order; owner and severity; reviewed within 180
    raise NotImplementedError("TODO 3")
