"""The ShipFast ontology: Customer, Shipment, Ticket, and the Escalate action.

Reads come from the warehouse marts (rebuilt by the pipeline, opened read-only).
Writes go to the app's own store (SQLite), never into the warehouse: the next
pipeline run would wipe them, and the warehouse is not a system of record.

Every action attempt is audited, including the ones that are refused.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    VIEWER = "viewer"
    OPS_LEAD = "ops_lead"


class Actor(BaseModel):
    model_config = ConfigDict(frozen=True)
    email: str
    role: Role


class Customer(BaseModel):
    model_config = ConfigDict(frozen=True)
    key: str
    name: str
    crm_id: str | None
    account_no: str | None
    contact_email: str | None
    city: str | None
    tier: str | None
    source: str


class Shipment(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    customer_key: str
    origin: str
    destination: str
    carrier: str
    status: str
    promised_date: date
    created_at: datetime
    delivered_at: datetime | None
    is_late: bool
    days_late: int
    is_open: bool


class Ticket(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    customer_key: str | None
    match_method: str
    requester_email: str
    subject: str
    shipment_id: str | None
    status: str
    priority: str
    created_at: datetime


class Escalation(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: int
    shipment_id: str
    customer_key: str
    priority: str
    reason: str
    status: str
    created_by: str
    created_at: datetime


class EscalateShipment(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
    shipment_id: str
    priority: str = Field(pattern="^(high|critical)$")
    reason: str


class ActionRefused(Exception):
    """A rule said no. Nothing changed, but the attempt is in the audit log."""


APP_SCHEMA = """
CREATE TABLE IF NOT EXISTS escalations (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    shipment_id  TEXT NOT NULL,
    customer_key TEXT NOT NULL,
    priority     TEXT NOT NULL,
    reason       TEXT NOT NULL,
    status       TEXT NOT NULL DEFAULT 'open',
    created_by   TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_escalation
    ON escalations (shipment_id) WHERE status = 'open';
CREATE TABLE IF NOT EXISTS audit_log (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    at      TEXT NOT NULL,
    actor   TEXT NOT NULL,
    role    TEXT NOT NULL,
    action  TEXT NOT NULL,
    params  TEXT NOT NULL,
    outcome TEXT NOT NULL,          -- 'ok' or 'refused'
    detail  TEXT
);
"""


class ShipFast:
    def __init__(self, warehouse: str | Path, app_db: str | Path) -> None:
        self.wh = duckdb.connect(str(warehouse), read_only=True)
        self.app = sqlite3.connect(str(app_db), check_same_thread=False)
        self.app.executescript(APP_SCHEMA)

    def close(self) -> None:
        self.wh.close()
        self.app.close()

    def _rows(self, sql: str, params: list[Any] | None = None) -> list[dict[str, Any]]:
        cur = self.wh.cursor()  # its own cursor: Streamlit serves each user on a thread
        cur.execute(sql, params or [])
        names = [d[0] for d in cur.description]
        return [dict(zip(names, row, strict=True)) for row in cur.fetchall()]

    # --- objects and links -------------------------------------------------------------
    def search_customers(self, text: str, limit: int = 25) -> list[Customer]:
        rows = self._rows(
            "SELECT customer_key AS key, * EXCLUDE (customer_key, match_score) "
            "FROM marts.dim_customers "
            "WHERE name ILIKE ? OR customer_key ILIKE ? OR account_no ILIKE ? "
            "ORDER BY name, customer_key LIMIT ?",
            [f"%{text}%", f"{text}%", f"{text}%", limit],
        )
        return [Customer(**r) for r in rows]

    def customer(self, key: str) -> Customer | None:
        rows = self._rows(
            "SELECT customer_key AS key, * EXCLUDE (customer_key, match_score) "
            "FROM marts.dim_customers WHERE customer_key = ?",
            [key],
        )
        return Customer(**rows[0]) if rows else None

    def summary(self, key: str) -> dict[str, Any]:
        rows = self._rows("SELECT * FROM marts.customer_360 WHERE customer_key = ?", [key])
        return rows[0] if rows else {}

    def shipments_of(self, customer: Customer, *, open_only: bool = False) -> list[Shipment]:
        where = " AND is_open" if open_only else ""
        rows = self._rows(
            "SELECT shipment_id AS id, * EXCLUDE (shipment_id, account_no, as_of_date) "
            f"FROM marts.fct_shipments WHERE customer_key = ?{where} ORDER BY created_at DESC",
            [customer.key],
        )
        return [Shipment(**r) for r in rows]

    def shipment(self, shipment_id: str) -> Shipment | None:
        rows = self._rows(
            "SELECT shipment_id AS id, * EXCLUDE (shipment_id, account_no, as_of_date) "
            "FROM marts.fct_shipments WHERE shipment_id = ?",
            [shipment_id],
        )
        return Shipment(**rows[0]) if rows else None

    def tickets_of(self, customer: Customer) -> list[Ticket]:
        rows = self._rows(
            "SELECT ticket_id AS id, customer_key, match_method, requester_email, subject, "
            "shipment_id, status, priority, created_at FROM marts.fct_tickets "
            "WHERE customer_key = ? ORDER BY created_at DESC",
            [customer.key],
        )
        return [Ticket(**r) for r in rows]

    def tickets_about(self, shipment: Shipment) -> list[Ticket]:
        rows = self._rows(
            "SELECT ticket_id AS id, customer_key, match_method, requester_email, subject, "
            "shipment_id, status, priority, created_at FROM marts.fct_tickets "
            "WHERE shipment_id = ? ORDER BY created_at DESC",
            [shipment.id],
        )
        return [Ticket(**r) for r in rows]

    # --- app-owned state -----------------------------------------------------------------
    def escalations(
        self, *, customer_key: str | None = None, status: str | None = None
    ) -> list[Escalation]:
        sql, params = "SELECT * FROM escalations WHERE 1 = 1", []
        if customer_key:
            sql, params = sql + " AND customer_key = ?", [*params, customer_key]
        if status:
            sql, params = sql + " AND status = ?", [*params, status]
        cur = self.app.execute(sql + " ORDER BY id DESC", params)
        names = [d[0] for d in cur.description]
        return [Escalation(**dict(zip(names, r, strict=True))) for r in cur.fetchall()]

    def escalation(self, escalation_id: int) -> Escalation:
        cur = self.app.execute("SELECT * FROM escalations WHERE id = ?", [escalation_id])
        names = [d[0] for d in cur.description]
        return Escalation(**dict(zip(names, cur.fetchone(), strict=True)))

    def audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        cur = self.app.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", [limit])
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]

    # --- the action ------------------------------------------------------------------------
    def escalate(self, action: EscalateShipment, actor: Actor) -> Escalation:
        try:
            shipment = self._check_escalation(action, actor)
        except ActionRefused as exc:
            self._audit(actor, action, "refused", str(exc))
            self.app.commit()
            raise
        return self._record_escalation(shipment, action, actor)

    def _record_escalation(
        self, shipment: Shipment, action: EscalateShipment, actor: Actor
    ) -> Escalation:
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self.app:  # commits both statements together, or rolls both back
            cur = self.app.execute(
                "INSERT INTO escalations (shipment_id, customer_key, priority, reason, "
                "created_by, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    shipment.id,
                    shipment.customer_key,
                    action.priority,
                    action.reason.strip(),
                    actor.email,
                    now,
                ],
            )
            escalation_id = cur.lastrowid
            self._audit(actor, action, "ok", f"escalation {escalation_id}")
        return self.escalation(escalation_id)

    def _check_escalation(self, action: EscalateShipment, actor: Actor) -> Shipment:
        #             a reason of at least 15 characters
        if actor.role is not Role.OPS_LEAD:
            raise ActionRefused("only an ops lead can escalate")
        shipment = self.shipment(action.shipment_id)
        if shipment is None:
            raise ActionRefused(f"no shipment {action.shipment_id}")
        if not shipment.is_open:
            raise ActionRefused(f"{shipment.id} is {shipment.status}; only open shipments")
        open_now = self.app.execute(
            "SELECT 1 FROM escalations WHERE shipment_id = ? AND status = 'open'", [shipment.id]
        ).fetchone()
        if open_now:
            raise ActionRefused(f"{shipment.id} already has an open escalation")
        if len(action.reason.strip()) < 15:
            raise ActionRefused("say why (at least 15 characters)")
        return shipment

    def _audit(self, actor: Actor, action: BaseModel, outcome: str, detail: str) -> None:
        self.app.execute(
            "INSERT INTO audit_log (at, actor, role, action, params, outcome, detail) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                datetime.now(UTC).isoformat(timespec="seconds"),
                actor.email,
                actor.role,
                type(action).__name__,
                json.dumps(action.model_dump()),
                outcome,
                detail,
            ],
        )
