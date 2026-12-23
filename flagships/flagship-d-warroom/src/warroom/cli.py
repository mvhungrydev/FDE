"""warroom scenario LGB [OAK ...]  |  warroom eval"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from warroom import evals
from warroom.network import Network
from warroom.tools import run_scenario


def main() -> None:
    parser = argparse.ArgumentParser(prog="warroom")
    parser.add_argument("command", choices=["scenario", "eval"])
    parser.add_argument("closed", nargs="*")
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    net = Network.load(args.root / "network.yaml")
    if args.command == "scenario":
        print(json.dumps(run_scenario(net, args.closed), indent=2))
        return
    # The optimiser must still prove every scenario's answer: run each through the tool and
    # score the tool's own output as if an agent had reported it word for word.
    failures = 0
    for s in evals.load(args.root / "scenarios.yaml"):
        out = run_scenario(net, s.closed)
        problems = evals.check(s, out, "", [out])
        failures += bool(problems)
        print(
            f"{'ok  ' if not problems else 'FAIL'} {s.name}"
            + "".join(f"\n     {p}" for p in problems)
        )
    sys.exit(1 if failures else 0)
