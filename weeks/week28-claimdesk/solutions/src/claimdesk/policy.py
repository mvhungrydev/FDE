"""Policies from the warehouse. In the prototype a CSV export stands in for it."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Policy:
    policy_id: str
    holder: str
    vehicle_vin: str
    start: date
    end: date
    glass_cover: bool
    glass_limit: float
    glass_deductible: float
    status: str  # active | expired | cancelled


class PolicyStore:
    def __init__(self, policies: list[Policy]):
        self._by_id = {p.policy_id: p for p in policies}

    @classmethod
    def from_csv(cls, path: Path) -> PolicyStore:
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        return cls(
            [
                Policy(
                    r["policy_id"],
                    r["holder"],
                    r["vehicle_vin"],
                    date.fromisoformat(r["start"]),
                    date.fromisoformat(r["end"]),
                    r["glass_cover"] == "yes",
                    float(r["glass_limit"]),
                    float(r["glass_deductible"]),
                    r["status"],
                )
                for r in rows
            ]
        )

    def get(self, policy_id: str) -> Policy | None:
        return self._by_id.get(policy_id)


def cover_problems(policy: Policy | None, loss_date: date) -> list[str]:
    """Why this policy does not cover a glass loss on this date. Empty means covered."""
    if policy is None:
        return ["no such policy"]
    problems = []
    if policy.status == "cancelled":
        problems.append("policy is cancelled")
    if not policy.start <= loss_date <= policy.end:
        problems.append(
            f"loss date {loss_date} is outside the policy period {policy.start} to {policy.end}"
        )
    if not policy.glass_cover:
        problems.append("policy has no glass cover")
    return problems
