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
    # TODO 3: cover problems (block); late notice, over the glass limit, VIN mismatch,
    raise NotImplementedError("TODO 3")
