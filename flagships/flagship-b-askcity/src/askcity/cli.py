"""askcity eval  |  askcity ask '<question>' (needs --claude)"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

from askcity import evals
from askcity.answer import answer
from askcity.db import connect
from askcity.semantic import Layer


def run_golden(root: Path) -> evals.Score:
    con, layer = connect(root / "data"), Layer.load(root / "semantic.yaml")
    results = []
    for item in yaml.safe_load((root / "golden.yaml").read_text())["questions"]:
        got = answer(item["question"], item["call"], con, layer)
        want = con.execute(item["reference"]).fetchall() if "reference" in item else None
        results.append((item.get("should_refuse", False), got.rows, want))
    return evals.score(results)


def main() -> None:
    parser = argparse.ArgumentParser(prog="askcity")
    parser.add_argument("command", choices=["eval"])
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    s = run_golden(args.root)
    print(
        f"numbers right: {s.correct}/{s.answered} ({s.accuracy:.0%}); refused correctly "
        f"{s.refused_correctly}/{s.should_refuse}; wrongly refused {s.refused_wrongly}; "
        f"answered when it should refuse {s.answered_wrongly}"
    )
    sys.exit(0 if s.correct == s.answered and s.answered_wrongly == 0 else 1)
