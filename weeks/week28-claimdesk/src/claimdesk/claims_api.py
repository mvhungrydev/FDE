"""The claims system (a SaaS API at the insurer). The prototype reads a JSON export."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class PastClaim:
    claim_id: str
    policy_id: str
    type: str
    loss_date: date
    amount: float
    status: str


class ClaimsAPI(Protocol):
    def history(self, policy_id: str) -> list[PastClaim]: ...


class FileClaimsAPI:
    def __init__(self, path: Path):
        raw = json.loads(path.read_text())["claims"]
        self._claims = [
            PastClaim(
                c["claim_id"],
                c["policy_id"],
                c["type"],
                date.fromisoformat(c["loss_date"]),
                c["amount"],
                c["status"],
            )
            for c in raw
        ]

    def history(self, policy_id: str) -> list[PastClaim]:
        return [c for c in self._claims if c.policy_id == policy_id]
