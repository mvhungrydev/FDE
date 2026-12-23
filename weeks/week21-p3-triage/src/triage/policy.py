"""ShipFast's rules for actions, in code. The model never decides an amount.

Late delivery credits (policy late-delivery, effective 2026-03-01):
  1-2 days late: none;  3-5 days: 10% of the freight charge;  6 or more: 25%.
Reroutes always need a person. Credits above APPROVAL_LIMIT need a person.
"""

from __future__ import annotations

from typing import Any

APPROVAL_LIMIT = 250.00  # dollars: credits above this wait for a supervisor
CREDIT_TABLE = ((6, 0.25), (3, 0.10))


def credit_for(days_late: int, freight_charge: float) -> float:
    """The credit in dollars (0.0 if none), never more than the freight charge."""
    # TODO 1: the table, rounded to cents, capped at the charge
    raise NotImplementedError("TODO 1")


def requires_approval(action: dict[str, Any]) -> bool:
    """Reroutes always; credits above the limit; escalations and answers never."""
    # TODO 2: decide from the action's type and amount
    raise NotImplementedError("TODO 2")
