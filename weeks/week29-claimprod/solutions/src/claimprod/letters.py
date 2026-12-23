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
    current, left = start, days
    while left:
        current += timedelta(days=1)
        if current.weekday() < 5 and current not in holidays:
            left -= 1
    return current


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
    # taken); refuse a letter with no clause, or citing a clause not in the wording
    deductible = policy.glass_deductible if policy else 0.0
    if decision.outcome == "paid" and decision.approved >= round(claimed - deductible, 2):
        return None
    kind = "decline" if decision.outcome == "declined" else "reduced"
    cited: list[str] = []
    for finding in findings:
        cited += [c for c in clauses_for(finding) if c not in cited]
    if kind == "reduced" and deductible and "G-3.2" not in cited:
        cited.append("G-3.2")
    if not cited:
        raise ValueError(f"{decision.claim_ref}: a {kind} letter must cite a policy clause")
    unknown = [c for c in cited if c not in clauses]
    if unknown:
        raise ValueError(f"{decision.claim_ref}: clauses not in the wording: {unknown}")
    due = business_days_after(decision.at.date(), LETTER_DAYS, holidays)
    lines = [
        f"Claim {decision.claim_ref}: we have {'declined' if kind == 'decline' else 'reduced'}"
        f" your claim of ${claimed:,.2f}"
        + ("." if kind == "decline" else f" and will pay ${decision.approved:,.2f}."),
        "This decision relies on these parts of your policy:",
    ]
    lines += [f"- {c} {clauses[c]}" for c in cited]
    lines.append(f"Reason recorded by {decision.handler}: {decision.note}")
    return Letter(decision.claim_ref, kind, cited, due, "\n".join(lines))
