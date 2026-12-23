"""The gateway's public data shapes: what its users see, whatever the upstreams send."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel


class Severity(StrEnum):
    EXTREME = "extreme"
    SEVERE = "severe"
    MODERATE = "moderate"
    MINOR = "minor"
    UNKNOWN = "unknown"


class Customer(BaseModel):
    id: int
    name: str
    city: str


class Alert(BaseModel):
    id: str
    event: str
    severity: Severity
    headline: str | None
    areas: list[str]  # lower-cased county names, e.g. ["dallas", "tarrant"]
    expires: datetime | None


class AtRiskCustomer(BaseModel):
    customer: Customer
    county: str
    alerts: list[Alert]


class Problem(BaseModel):
    """Error body, loosely following RFC 9457 "problem details"."""

    title: str
    detail: str
    status: int
    request_id: str | None = None
