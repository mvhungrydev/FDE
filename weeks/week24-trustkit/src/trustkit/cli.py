"""trustkit: run the checks a security reviewer will ask about.

    trustkit scan .                 # secrets in the repository (exit 1 if any)
    trustkit threats                # check security/threats.yaml; print the risk table
    trustkit questions              # what is still unanswered in the questionnaire
    trustkit audit-verify audit.jsonl --key-env AUDIT_KEY [--head <mac>]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from trustkit import questionnaire, threats
from trustkit.audit import AuditChain
from trustkit.scrub import scan_tree


def main() -> None:
    parser = argparse.ArgumentParser(prog="trustkit")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("scan").add_argument("root", type=Path, nargs="?", default=Path("."))
    sub.add_parser("threats").add_argument("--root", type=Path, default=Path("."))
    sub.add_parser("questions").add_argument("--root", type=Path, default=Path("."))
    audit = sub.add_parser("audit-verify")
    audit.add_argument("log", type=Path)
    audit.add_argument("--key-env", default="AUDIT_KEY")
    audit.add_argument("--head")
    args = parser.parse_args()

    if args.command == "scan":
        leaks = scan_tree(args.root)
        for leak in leaks:
            print(f"{leak.path}:{leak.line}: {leak.kind}")
        sys.exit(1 if leaks else 0)
    if args.command == "threats":
        model = threats.load(args.root / "security" / "threats.yaml")
        problems = threats.check(model, args.root)
        print(threats.table(model))
        print(f"\nOWASP LLM Top 10 (2026) not covered: {threats.coverage(model)['missing']}")
        for p in problems:
            print(f"  {p}")
        sys.exit(1 if problems else 0)
    if args.command == "questions":
        problems = questionnaire.check(
            questionnaire.load(args.root / "security" / "questionnaire.yaml"), args.root)
        for p in problems:
            print(f"  {p}")
        sys.exit(1 if problems else 0)
    key = os.environ[args.key_env].encode()
    problems = AuditChain(args.log, key).verify(args.head)
    for p in problems:
        print(f"  {p}")
    print("intact" if not problems else f"{len(problems)} problem(s)")
    sys.exit(1 if problems else 0)
