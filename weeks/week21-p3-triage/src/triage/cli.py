"""Triage tickets from the golden set (or your own JSON), and approve what needs it.

uv run triage run P3-0007                 # one ticket, live; prints the proposal
uv run triage run P3-0007 --baseline      # the same, offline
uv run triage queue --limit 20            # many tickets -> proposals.jsonl
uv run triage pending                     # proposals waiting for a person
uv run triage approve P3-0007 --as dana   # record a decision in approvals.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from triage.evaluate import DATA, run_all

PROPOSALS, APPROVALS = Path("proposals.jsonl"), Path("approvals.jsonl")


def golden() -> list[dict]:
    return [json.loads(x) for x in (DATA / "golden.jsonl").read_text().splitlines()]


def decided() -> set[str]:
    if not APPROVALS.exists():
        return set()
    return {json.loads(x)["ticket_id"] for x in APPROVALS.read_text().splitlines() if x}


def main() -> None:
    parser = argparse.ArgumentParser(description="ShipFast support triage")
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run")
    run.add_argument("ticket_id")
    run.add_argument("--baseline", action="store_true")
    queue = sub.add_parser("queue")
    queue.add_argument("--limit", type=int, default=20)
    queue.add_argument("--baseline", action="store_true")
    sub.add_parser("pending")
    approve = sub.add_parser("approve")
    approve.add_argument("ticket_id")
    approve.add_argument("--as", dest="who", required=True)
    approve.add_argument("--deny", action="store_true")
    args = parser.parse_args()

    if args.command in ("run", "queue"):
        tickets = (
            [t for t in golden() if t["ticket_id"] == args.ticket_id]
            if args.command == "run"
            else golden()[: args.limit]
        )
        proposals, _ = asyncio.run(run_all(not args.baseline, tickets, Path("traces.jsonl")))
        with PROPOSALS.open("a") as out:
            for p in proposals:
                out.write(json.dumps(p.to_dict()) + "\n")
                print(
                    json.dumps(p.to_dict(), indent=1)
                    if args.command == "run"
                    else f"{p.ticket_id} {p.topic:9} {p.action} "
                    f"{'NEEDS APPROVAL' if p.requires_approval else ''} {p.flags}"
                )
    elif args.command == "pending":
        done = decided()
        for line in PROPOSALS.read_text().splitlines() if PROPOSALS.exists() else []:
            p = json.loads(line)
            if p["requires_approval"] and p["ticket_id"] not in done:
                print(f"{p['ticket_id']} {p['action']}  flags={p['flags']}")
    else:
        record = {
            "ticket_id": args.ticket_id,
            "approved": not args.deny,
            "by": args.who,
            "at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        with APPROVALS.open("a") as out:
            out.write(json.dumps(record) + "\n")
        print(record)
