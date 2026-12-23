"""The human decision. The desk proposes; a named handler decides; everything is recorded."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from claimdesk.models import Claim
from claimdesk.policy import Policy


class NotAllowed(Exception):
    pass


@dataclass(frozen=True)
class Decision:
    claim_ref: str
    route: str
    outcome: str  # paid | declined
    proposed: float
    approved: float
    handler: str
    note: str
    at: datetime


def proposed_payout(claim: Claim, policy: Policy | None) -> float:
    if policy is None or not policy.glass_cover:
        return 0.0
    return round(max(0.0, min(claim.amount, policy.glass_limit) - policy.glass_deductible), 2)


def decide(
    ref: str,
    route: str,
    proposed: float,
    handler: str,
    at: datetime,
    outcome: str = "paid",
    amount: float | None = None,
    note: str = "",
) -> Decision:
    # TODO 5: the rules from Lesson 4; return the Decision
    raise NotImplementedError("TODO 5")
