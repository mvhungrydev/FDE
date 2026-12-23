"""scopekit check FOLDER    (the folder has call-*.md, metrics.yaml, sizing.yaml, proposal.md)"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import yaml

from scopekit import metrics, notes, proposal, sizing


def load_metrics(path: Path) -> list[metrics.Metric]:
    return [metrics.Metric(**m) for m in yaml.safe_load(path.read_text())["metrics"]]


def main() -> None:
    parser = argparse.ArgumentParser(prog="scopekit")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check").add_argument("folder", type=Path)
    sub.add_parser("summary").add_argument("folder", type=Path)
    args = parser.parse_args()
    folder: Path = args.folder
    items = notes.load(folder)
    if args.command == "summary":
        print(notes.summary(items))
        return
    found = [f"notes: {p}" for p in notes.check(items)]
    chosen = load_metrics(folder / "metrics.yaml")
    found += [f"metrics: {p}" for p in metrics.check_set(chosen, date.today())]
    raw = yaml.safe_load((folder / "sizing.yaml").read_text())
    result = sizing.size(sizing.Inputs(**{k: tuple(v) for k, v in raw.items()}))
    found += [
        f"proposal: {p}" for p in proposal.check((folder / "proposal.md").read_text(), chosen)
    ]
    print(
        f"sizing: net per year {result.net_per_year[0]:,.0f} to "
        f"{result.net_per_year[1]:,.0f}; {sizing.verdict(result)}"
    )
    print("\n".join(found) or "ready to send")
    sys.exit(1 if found else 0)
