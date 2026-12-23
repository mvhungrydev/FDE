"""adoptkit report  |  adoptkit handover"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from adoptkit import adoption, handover

COMMANDS = ["adoptkit report", "adoptkit handover"]


def main() -> None:
    parser = argparse.ArgumentParser(prog="adoptkit")
    parser.add_argument("command", choices=["report", "handover"])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root: Path = args.root
    if args.command == "report":
        events = adoption.load(root / "data" / "events.jsonl")
        claims = yaml.safe_load((root / "data" / "glass_claims.yaml").read_text())
        rows = adoption.weekly(events, claims["weeks"])
        print("week       handlers decisions coverage median_h  faster")
        for week, r in rows.items():
            saved = adoption.improvement(claims["baseline_median_hours"], r["median_hours"])
            print(
                f"{week}  {r['handlers']:8} {r['decisions']:9} {r['coverage']:8.0%} "
                f"{r['median_hours']:8} {saved:7.0%}"
            )
        stats, flagged = adoption.overrides(events)
        print(
            "overrides: "
            + ", ".join(f"{s.handler} {s.override_rate:.0%} of {s.decisions}" for s in stats)
        )
        print("talk to: " + (", ".join(flagged) or "nobody"))
        return
    problems = handover.check_docs(root, COMMANDS)
    problems += handover.check_demo(root / "docs" / "demo-plan.yaml")
    print("\n".join(problems) or "ready to hand over")
    sys.exit(1 if problems else 0)
