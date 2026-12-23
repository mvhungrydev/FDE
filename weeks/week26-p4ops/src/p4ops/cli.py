"""p4ops: rollback, runbook checks and drill scoring.

p4ops rollback --cluster p3 --service p3-triage --reason "..." --operator mike
p4ops runbooks                       # check runbooks/ against alerts.yaml
p4ops drill drills/2026-12-28-endpoint.yaml
"""

from __future__ import annotations

import argparse
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

from p4ops import drill, runbooks


def main() -> None:
    parser = argparse.ArgumentParser(prog="p4ops")
    sub = parser.add_subparsers(dest="command", required=True)
    rb = sub.add_parser("rollback")
    for flag in ("--cluster", "--service", "--reason", "--operator"):
        rb.add_argument(flag, required=True)
    rb.add_argument("--known-good")
    sub.add_parser("runbooks").add_argument("--root", type=Path, default=Path("."))
    sub.add_parser("drill").add_argument("timeline", type=Path)
    args = parser.parse_args()

    if args.command == "rollback":  # pragma: no cover - needs AWS
        import boto3

        from p4ops.rollback import Rollback

        rollback = Rollback(
            boto3.client("ecs"), boto3.client("ssm"), args.cluster, args.service, args.known_good
        )
        target = rollback.run(args.reason, args.operator)
        print("\n".join(rollback.log))
        print(f"rolled back to {target}")
    elif args.command == "runbooks":
        alerts = yaml.safe_load((args.root / "alerts.yaml").read_text())["alerts"]
        problems = runbooks.check(args.root / "runbooks", alerts, args.root, date.today())
        print("\n".join(f"  {p}" for p in problems) or "runbooks ready")
        sys.exit(1 if problems else 0)
    else:
        raw = yaml.safe_load(args.timeline.read_text())
        events = [
            drill.Event(e["kind"], datetime.fromisoformat(str(e["at"])), e.get("note", ""))
            for e in raw["events"]
        ]
        print(drill.postmortem(raw["title"], events))
