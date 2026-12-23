"""What ShipFast needs out of its documents, as Pydantic models.

Two layers of rules:
- Types, required fields, enums, simple patterns: the API's structured outputs
  enforce these while the model writes (it literally cannot produce other JSON).
- Ranges, lengths and cross-field checks (do the line weights add up to the total?):
  the API cannot enforce these. Pydantic checks them after the fact, and a failure
  starts a repair turn (extract.py).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

WEIGHT_TOLERANCE = 0.01  # 1%: rounding on paper forms is normal; 10% is not


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Party(Strict):
    name: str = Field(description="Company name exactly as written, legal suffix included")
    street: str
    city: str
    state: str = Field(description="State or province code, e.g. TX or NL")
    postal_code: str
    country: Literal["US", "MX", "CA"] = Field(description="ISO country code")


class LineItem(Strict):
    pieces: int = Field(ge=1)
    description: str
    weight_lb: float = Field(gt=0, description="Pounds. Convert kg to lb (1 kg = 2.20462 lb)")
    freight_class: str | None = Field(
        description="NMFC class as written, e.g. '55' or '92.5'; null if not given"
    )
    hazmat: bool = Field(description="True if the line is marked hazardous (HM, X, UN number)")
    un_number: str | None = Field(
        pattern=r"^UN\d{4}$", description="e.g. UN1263; null if not hazardous"
    )


class BillOfLading(Strict):
    """A straight bill of lading, the contract and receipt for one shipment."""

    bol_number: str = Field(pattern=r"^SF-\d{6}$", description="e.g. SF-240117")
    ship_date: date
    carrier: str
    pro_number: str | None = Field(description="Carrier's tracking (PRO) number; null if none")
    shipper: Party
    consignee: Party
    items: list[LineItem] = Field(min_length=1)
    total_pieces: int = Field(ge=1, description="Total as stated on the document")
    total_weight_lb: float = Field(gt=0, description="Total as stated, converted to lb")
    hazmat: bool = Field(description="True if any line is hazardous")
    special_instructions: str | None = Field(
        description="Delivery or handling instructions; null if none or 'none'"
    )

    @model_validator(mode="after")
    def totals_add_up(self) -> BillOfLading:
        # TODO 1: pieces must add up; weights within WEIGHT_TOLERANCE; hazmat consistent
        raise NotImplementedError("TODO 1")


class DamageClaim(Strict):
    """A customer's claim that goods arrived damaged."""

    claimant_company: str
    contact_name: str | None
    contact_email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$")
    shipment_id: str | None = Field(
        pattern=r"^SH-\d{7}$", description="The shipment the claim is about; null if absent"
    )
    delivered_date: date | None = Field(
        description="Resolve relative dates ('yesterday') from the email's date; null if unknown"
    )
    damage_description: str = Field(description="One or two sentences, in English")
    damaged_items: list[str] = Field(description="Each damaged item or package, in English")
    claimed_amount_usd: float | None = Field(ge=0, description="null if no amount stated yet")
    photos_attached: bool
    noted_on_receipt: bool | None = Field(
        description="Was the damage written on the delivery receipt? null if not said"
    )
    language: Literal["en", "es", "other"]


SCHEMAS: dict[str, type[Strict]] = {"bol": BillOfLading, "claim": DamageClaim}


def review_reasons(kind: str, value: BaseModel) -> list[str]:
    """Business rules that don't make the data *invalid* but need a person."""
    reasons = []
    if kind == "claim":
        if value.shipment_id is None:
            reasons.append("no shipment id: ask the customer")
        if value.claimed_amount_usd is not None and value.claimed_amount_usd > 5000:
            reasons.append("claim over $5,000: supervisor approval")
    if kind == "bol" and value.hazmat:
        reasons.append("hazmat: check placards and emergency contact")
    return reasons
