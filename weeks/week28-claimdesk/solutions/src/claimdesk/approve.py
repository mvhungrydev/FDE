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
    if not handler.strip():
        raise NotAllowed("a named handler must decide")
    if route == "siu":
        raise NotAllowed("referred to the special investigations unit; the desk cannot decide")
    if outcome not in ("paid", "declined"):
        raise NotAllowed(f"unknown outcome {outcome!r}")
    approved = 0.0 if outcome == "declined" else (proposed if amount is None else amount)
    if approved < 0:
        raise NotAllowed("a payout cannot be negative")
    changed = outcome == "declined" or round(approved, 2) != round(proposed, 2)
    if (changed or route == "decline_review") and not note.strip():
        raise NotAllowed("a note is required when declining or changing the proposed amount")
    return Decision(
        ref, route, outcome, proposed, round(approved, 2), handler.strip(), note.strip(), at
    )
