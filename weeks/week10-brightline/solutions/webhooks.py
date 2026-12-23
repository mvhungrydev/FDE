"""Receive CRM webhooks safely: verify the signature, store the event, process it later.

The CRM signs every delivery like this (the same scheme Stripe uses):

    Brightline-Signature: t=1767225600,v1=5257a869e7ec...8d8bd   (64 hex chars)

v1 is HMAC-SHA256(secret, f"{t}." + raw_body) in hex. During a secret rotation the
CRM sends two v1 values, one per secret, so the receiver must accept any of them.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import sqlite3
import time
from collections.abc import Callable, Sequence
from typing import Any

TOLERANCE_SECONDS = 300


class SignatureError(Exception):
    """The delivery is not provably from the CRM. Answer 401 and do nothing else."""


def sign(secret: bytes, timestamp: int, body: bytes) -> str:
    """Build a signature header. The CRM does this; tests and tools use it too."""
    digest = hmac.new(secret, f"{timestamp}.".encode() + body, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def parse_header(header: str) -> tuple[int, list[str]]:
    """Split 't=...,v1=...,v1=...' into the timestamp and the list of signatures."""
    timestamp: int | None = None
    signatures: list[str] = []
    for item in header.split(","):
        key, _, value = item.strip().partition("=")
        if key == "t":
            try:
                timestamp = int(value)
            except ValueError:
                raise SignatureError("timestamp is not a number") from None
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp is None or not signatures:
        raise SignatureError("malformed signature header")
    return timestamp, signatures


def verify(
    secrets: Sequence[bytes],
    header: str,
    body: bytes,
    *,
    now: float | None = None,
    tolerance: int = TOLERANCE_SECONDS,
) -> int:
    """Return the signed timestamp if the delivery is genuine; raise SignatureError if not."""
    timestamp, signatures = parse_header(header)
    now = time.time() if now is None else now
    if abs(now - timestamp) > tolerance:
        raise SignatureError("timestamp outside tolerance")
    signed = f"{timestamp}.".encode() + body
    for secret in secrets:
        expected = hmac.new(secret, signed, hashlib.sha256).hexdigest()
        if any(hmac.compare_digest(expected, candidate) for candidate in signatures):
            return timestamp
    raise SignatureError("no matching signature")


class Inbox:
    """A durable inbox: accept fast, process later, never twice.

    One row per event id. status is 'pending', 'done' or 'failed'.
    """

    MAX_ATTEMPTS = 5

    def __init__(self, path: str = ":memory:") -> None:
        self.con = sqlite3.connect(path, check_same_thread=False)
        self.con.execute(
            """
            CREATE TABLE IF NOT EXISTS inbox (
                event_id    TEXT PRIMARY KEY,
                type        TEXT NOT NULL,
                payload     TEXT NOT NULL,
                status      TEXT NOT NULL DEFAULT 'pending',
                attempts    INTEGER NOT NULL DEFAULT 0,
                last_error  TEXT,
                received_at REAL NOT NULL
            )
            """
        )
        self.con.commit()

    def accept(self, event: dict[str, Any]) -> bool:
        """Store a new event. Return False if this event id was seen before."""
        if not isinstance(event.get("id"), str) or not isinstance(event.get("type"), str):
            raise ValueError("event needs a string 'id' and 'type'")
        cursor = self.con.execute(
            "INSERT OR IGNORE INTO inbox (event_id, type, payload, received_at) "
            "VALUES (?, ?, ?, ?)",
            (event["id"], event["type"], json.dumps(event), time.time()),
        )
        self.con.commit()
        return cursor.rowcount == 1

    def pending(self) -> list[dict[str, Any]]:
        rows = self.con.execute(
            "SELECT payload FROM inbox WHERE status = 'pending' ORDER BY received_at, event_id"
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def status(self, event_id: str) -> tuple[str, int] | None:
        row = self.con.execute(
            "SELECT status, attempts FROM inbox WHERE event_id = ?", (event_id,)
        ).fetchone()
        return None if row is None else (row[0], row[1])

    def _finish(self, event_id: str, error: str | None) -> None:
        if error is None:
            self.con.execute(
                "UPDATE inbox SET status = 'done', attempts = attempts + 1, last_error = NULL "
                "WHERE event_id = ?",
                (event_id,),
            )
        else:
            self.con.execute(
                "UPDATE inbox SET attempts = attempts + 1, last_error = ?, "
                "status = CASE WHEN attempts + 1 >= ? THEN 'failed' ELSE 'pending' END "
                "WHERE event_id = ?",
                (error, self.MAX_ATTEMPTS, event_id),
            )
        self.con.commit()


def process_pending(inbox: Inbox, handler: Callable[[dict[str, Any]], None]) -> dict[str, int]:
    """Run the handler over every pending event. One bad event never blocks the rest."""
    counts = {"done": 0, "errors": 0}
    for event in inbox.pending():
        try:
            handler(event)
        except Exception as exc:  # noqa: BLE001 - we record every failure, whatever it is
            inbox._finish(event["id"], f"{type(exc).__name__}: {exc}")
            counts["errors"] += 1
        else:
            inbox._finish(event["id"], None)
            counts["done"] += 1
    return counts
