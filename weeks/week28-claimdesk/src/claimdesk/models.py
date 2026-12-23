from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Claim:
    """What the desk extracts from a first notice of loss (FNOL) email and its attachment."""

    policy_id: str
    loss_date: date
    notice_date: date
    damage: str  # free text: "windscreen crack", "driver door glass"
    amount: float  # USD, from the invoice or quote
    document: str  # "invoice" or "quote"
    vin: str | None = None
    vendor: str | None = None
