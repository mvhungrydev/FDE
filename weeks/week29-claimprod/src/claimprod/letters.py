"""The Week 29 requirement change: decision letters that cite the policy wording.

Compliance's new rule: every declined or reduced payout gets a letter that names the
policy clause it relies on, sent within 15 business days of the decision.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta  # noqa: F401 - used in TODO 4
from pathlib import Path

from claimdesk.approve import Decision
from claimdesk.checks import Finding
from claimdesk.policy import Policy

LETTER_DAYS = 15
HEADING = re.compile(r"^## (?P<id>[A-Z]+-\d+\.\d+) (?P<title>.+)$", re.MULTILINE)


def wording(path: Path) -> dict[str, str]:
    """Clause id -> title, from the policy wording."""
    return {m["id"]: m["title"] for m in HEADING.finditer(path.read_text())}


def clauses_for(finding: Finding) -> list[str]:
    """The clause each finding relies on."""
    if finding.code == "not_covered":
        if "cancelled" in finding.message:
            return ["GEN-4.3"]
        if "outside the policy period" in finding.message:
            return ["GEN-2.1"]
        if "no glass cover" in finding.message:
            return ["G-1.1"]
        return []
    return {"over_limit": ["G-3.1"], "vin_mismatch": ["G-4.1"], "late_notice": ["GEN-6.2"]}.get(
        finding.code, []
    )


def business_days_after(start: date, days: int, holidays: set[date]) -> date:
    # TODO 4: skip Saturdays, Sundays and holidays; the start day itself does not count
    raise NotImplementedError("TODO 4")


@dataclass(frozen=True)
class Letter:
    claim_ref: str
    kind: str  # decline | reduced
    clauses: list[str]
    due: date
    text: str


def letter(
    decision: Decision,
    claimed: float,
    policy: Policy | None,
    findings: list[Finding],
    clauses: dict[str, str],
    holidays: set[date],
) -> Letter | None:
    """None when no letter is required (paid in full, less only the deductible)."""
    # TODO 5: decide if a letter is needed; cite clauses (deductible: G-3.2 when it was
    raise NotImplementedError("TODO 5")
