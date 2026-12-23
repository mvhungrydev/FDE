"""Business logic with no HTTP in it: easy to test, easy to explain."""

from gateway.models import Alert, AtRiskCustomer, Customer

# Which county each city the CRM uses sits in. A real deployment would look this
# up; for P1 it's a reviewed table, which is also the honest answer for a demo.
CITY_COUNTY = {
    "dallas": "dallas",
    "fort worth": "tarrant",
    "austin": "travis",
    "houston": "harris",
    "san antonio": "bexar",
    "el paso": "el paso",
}


def at_risk(customers: list[Customer], alerts: list[Alert]) -> list[AtRiskCustomer]:
    """Customers whose city's county has at least one active alert."""
    # TODO (Stage 4): index alerts by county, then return one AtRiskCustomer per
    # customer whose city (any case, spaces stripped) maps through CITY_COUNTY to a
    # county with alerts. Customers in unknown cities are skipped.
    raise NotImplementedError
