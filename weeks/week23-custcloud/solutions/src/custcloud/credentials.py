"""Credentials for working inside a customer's account: assume the role they gave you.

The customer creates a role in their account that trusts your account, with a condition
that the caller presents an ExternalId they chose. You never hold long-lived keys for
their account; every hour or so you assume the role again and get fresh temporary
credentials. A worker that runs all day must refresh before they expire, not after.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

SESSION_NAME = re.compile(r"^[\w+=,.@-]{2,64}$")  # what STS accepts for RoleSessionName


@dataclass(frozen=True)
class Creds:
    access_key: str
    secret_key: str
    session_token: str
    expires_at: float  # unix seconds


@dataclass
class AssumedRole:
    """Credentials for one role, assumed on first use and refreshed ahead of expiry."""

    sts: Any  # a boto3 STS client in your own account
    role_arn: str
    external_id: str
    session_name: str
    source_identity: str | None = None  # who is acting (stays in the customer's CloudTrail)
    duration: int = 3600
    refresh_margin: int = 300  # refresh this many seconds before expiry
    clock: Callable[[], float] = time.time
    _creds: Creds | None = field(default=None, init=False)
    refreshes: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if not SESSION_NAME.match(self.session_name):
            raise ValueError(f"invalid session name {self.session_name!r}")

    def get(self) -> Creds:
        """Current credentials; assumes the role again when they are close to expiry."""
        if self._creds is None or self._creds.expires_at - self.clock() <= self.refresh_margin:
            args: dict[str, Any] = {
                "RoleArn": self.role_arn,
                "RoleSessionName": self.session_name,
                "ExternalId": self.external_id,
                "DurationSeconds": self.duration,
            }
            if self.source_identity:
                args["SourceIdentity"] = self.source_identity
            raw = self.sts.assume_role(**args)["Credentials"]
            self._creds = Creds(
                raw["AccessKeyId"],
                raw["SecretAccessKey"],
                raw["SessionToken"],
                _seconds(raw["Expiration"]),
            )
            self.refreshes += 1
        return self._creds


def _seconds(expiration: datetime | str) -> float:
    if isinstance(expiration, str):
        expiration = datetime.fromisoformat(expiration.replace("Z", "+00:00"))
    return expiration.timestamp()
