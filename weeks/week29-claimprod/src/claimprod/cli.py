"""claimprod eval [--claude]  |  claimprod signoff"""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

import yaml
from claimdesk.claims_api import FileClaimsAPI
from claimdesk.extract import RegexModel
from claimdesk.policy import PolicyStore

from claimprod import evals, signoff


def main() -> None:
    parser = argparse.ArgumentParser(prog="claimprod")
    parser.add_argument("command", choices=["eval", "signoff"])
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--claude", action="store_true")
    args = parser.parse_args()
    root: Path = args.root
    if args.command == "signoff":
        raw = yaml.safe_load((root / "security" / "signoff.yaml").read_text())
        problems = signoff.check(raw, root, date.today())
    else:
        if args.claude:  # pragma: no cover - needs credentials
            import anthropic
            from claimdesk.extract import ClaudeModel

            model = ClaudeModel(anthropic.Anthropic())
        else:
            model = RegexModel()
        golden = evals.load(root / "data" / "golden.jsonl")
        cases = evals.run(
            golden,
            model,
            PolicyStore.from_csv(root / "data" / "policies.csv"),
            FileClaimsAPI(root / "data" / "claims_api.json"),
        )
        fields = evals.score_fields({r: c.claim for r, c in cases.items()}, golden)
        routes = evals.score_routes(cases, golden)
        limits = evals.Thresholds(**yaml.safe_load((root / "thresholds.yaml").read_text()))
        print("field accuracy: " + ", ".join(f"{k} {v:.0%}" for k, v in fields.accuracy.items()))
        print(
            f"exact {fields.exact:.0%}; extraction failures {fields.failures}; "
            f"route accuracy {routes.accuracy:.0%}"
        )
        for ref, expected, predicted, level in routes.errors:
            print(f"  {level:8} {ref}: expected {expected}, got {predicted}")
        problems = evals.gate(fields, routes, limits, len(golden))
    print("\n".join(problems) or "pass")
    sys.exit(1 if problems else 0)
