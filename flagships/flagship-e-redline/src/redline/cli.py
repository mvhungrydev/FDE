"""redline review CONTRACT  |  redline eval

Both read predictions.json (a model's raw output per contract) for the offline demo.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import yaml

from redline.cite import Span, locate
from redline.evals import score
from redline.extract import cite
from redline.playbook import assess

NOTICE = "This assists contract reviewers. It is not legal advice."


def main() -> None:
    parser = argparse.ArgumentParser(prog="redline")
    parser.add_argument("command", choices=["review", "eval"])
    parser.add_argument("contract", nargs="?")
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    root: Path = args.root
    preds = json.loads((root / "predictions.json").read_text())
    print(NOTICE)
    if args.command == "review":
        name = Path(args.contract).name
        text = (root / "contracts" / name).read_text()
        playbook = yaml.safe_load((root / "playbook.yaml").read_text())
        findings, rejected = cite(preds[name], text)
        for f in findings:
            a = assess(f, playbook)
            print(
                f'[{a.position:12}] {f.clause_type}: {a.reason}\n    "{" ".join(f.quote.split())}"'
            )
        for r in rejected:
            print(f"[rejected    ] {r}")
        return
    labels = json.loads((root / "labels.json").read_text())
    predicted, gold, rejected = [], [], 0
    for name, items in labels.items():
        text = (root / "contracts" / name).read_text()
        for item in items:
            span = locate(item["quote"], text)
            assert span is not None, f"gold quote not in {name}: {item['quote'][:40]}"
            gold.append((item["clause_type"], Span(span.start, span.end)))
        findings, bad = cite(preds.get(name, []), text)
        rejected += len(bad)
        predicted += [(f.clause_type, Span(f.start, f.end)) for f in findings]
    for t in score(predicted, gold).values():
        print(
            f"{t.clause_type:36} precision {t.precision:.2f}  recall {t.recall:.2f}  "
            f"({t.true_positives}/{t.predicted} predicted, {t.labelled} labelled)"
        )
    print(f"rejected before scoring: {rejected}")
