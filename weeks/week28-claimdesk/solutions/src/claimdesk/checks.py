"""Checks a handler would do by hand, done before the handler opens the claim."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta  # noqa: F401 - used in TODO 3

from claimdesk.claims_api import ClaimsAPI
from claimdesk.models import Claim
from claimdesk.policy import PolicyStore, cover_problems  # noqa: F401 - used in TODO 3

LATE_NOTICE_DAYS = 30
REPEAT_WINDOW_DAYS = 60


@dataclass(frozen=True)
class Finding:
    code: str
    severity: str  # block (not covered) | fraud (refer to SIU) | review (handler looks)
    message: str


def check(claim: Claim, policies: PolicyStore, claims: ClaimsAPI) -> list[Finding]:
    # quote instead of invoice (review); another glass claim within 60 days (fraud)
    policy = policies.get(claim.policy_id)
    findings = [Finding("not_covered", "block", p) for p in cover_problems(policy, claim.loss_date)]
    if policy is None:
        return findings
    late = (claim.notice_date - claim.loss_date).days
    if late > LATE_NOTICE_DAYS:
        findings.append(Finding("late_notice", "review", f"reported {late} days after the loss"))
    if policy.glass_cover and claim.amount > policy.glass_limit:
        findings.append(
            Finding(
                "over_limit",
                "review",
                f"{claim.amount:,.2f} is over the glass limit "
                f"{policy.glass_limit:,.2f}; payout is capped",
            )
        )
    if claim.vin and claim.vin != policy.vehicle_vin:
        findings.append(
            Finding("vin_mismatch", "review", f"invoice VIN {claim.vin} is not the insured vehicle")
        )
    if claim.document == "quote":
        findings.append(Finding("quote_only", "review", "a quote, not an invoice: pay on invoice"))
    window = timedelta(days=REPEAT_WINDOW_DAYS)
    for past in claims.history(claim.policy_id):
        if past.type == "glass" and abs(past.loss_date - claim.loss_date) <= window:
            findings.append(
                Finding(
                    "repeat_glass",
                    "fraud",
                    f"glass claim {past.claim_id} on {past.loss_date} "
                    f"({past.status}, {past.amount:,.2f})",
                )
            )
    return findings
