"""ShipFast's data (exported from P2's warehouse) and policy documents, in memory."""

from __future__ import annotations

import json
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel

DATA = Path(os.environ.get("SHIPFAST_DATA", Path(__file__).resolve().parents[2] / "data"))


class Customer(BaseModel):
    key: str
    name: str
    city: str
    tier: str
    contact_email: str
    account_no: str


class Shipment(BaseModel):
    shipment_id: str
    customer_key: str
    origin: str
    destination: str
    carrier: str
    status: str
    promised_date: str
    created_at: str
    delivered_at: str | None


class Ticket(BaseModel):
    ticket_id: str
    customer_key: str
    requester_email: str
    subject: str
    topic: str
    shipment_id: str | None
    status: str
    priority: str
    created_at: str


@dataclass(frozen=True)
class Policy:
    doc_id: str
    title: str
    audience: str
    effective: str
    body: str
    superseded_by: str | None = None


@dataclass
class Store:
    customers: dict[str, Customer] = field(default_factory=dict)
    shipments: dict[str, Shipment] = field(default_factory=dict)
    tickets: dict[str, Ticket] = field(default_factory=dict)
    policies: dict[str, Policy] = field(default_factory=dict)
    holds: list[dict[str, str]] = field(default_factory=list)  # Week 18: actions taken

    @classmethod
    def load(cls, folder: Path = DATA) -> Store:
        raw: dict[str, Any] = json.loads((folder / "shipfast.json").read_text())
        store = cls(
            customers={c["key"]: Customer(**c) for c in raw["customers"]},
            shipments={s["shipment_id"]: Shipment(**s) for s in raw["shipments"]},
            tickets={t["ticket_id"]: Ticket(**t) for t in raw["tickets"]},
        )
        for path in sorted((folder / "policies").rglob("*.md")):
            front, body = path.read_text().split("\n---\n", 1)
            meta = yaml.safe_load(front.removeprefix("---\n"))
            store.policies[meta["id"]] = Policy(
                doc_id=meta["id"],
                title=meta["title"],
                audience=meta["audience"],
                effective=str(meta["effective"]),
                body=body.strip(),
                superseded_by=meta.get("superseded_by"),
            )
        return store

    def shipments_of(self, customer_key: str) -> list[Shipment]:
        return [s for s in self.shipments.values() if s.customer_key == customer_key]

    def current_public_policies(self) -> list[Policy]:
        return [
            p for p in self.policies.values() if p.audience == "public" and p.superseded_by is None
        ]


def words(text: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2]


def search_sections(
    policies: list[Policy], query: str, limit: int
) -> list[tuple[float, Policy, str, str]]:
    """Score every '## section' by idf-weighted word overlap. Small and dependency-free;
    Week 15's retriever is the production version."""
    sections = []
    for p in policies:
        for block in re.split(r"\n(?=## )", p.body):
            heading = block.splitlines()[0].lstrip("# ").strip()
            sections.append((p, heading, block))
    df = Counter(w for _, h, b in sections for w in set(words(f"{h} {b}")))
    n = len(sections)
    scored = []
    q = set(words(query))
    for p, heading, block in sections:
        present = q & set(words(f"{p.title} {heading} {block}"))
        score = sum(math.log(1 + n / df[w]) for w in present if df[w])
        if score > 0:
            scored.append((score, p, heading, block))
    scored.sort(key=lambda t: (-t[0], t[1].doc_id, t[2]))
    return scored[:limit]
