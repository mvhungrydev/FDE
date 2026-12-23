"""docex: extract structured data from ShipFast's documents.

docex extract data/docs/bol-02.txt                  # one document, printed as JSON
docex run data/docs --out results/                  # a folder, 4 at a time
docex eval --record                                 # score against the labels (live)
docex eval                                          # replay the recording: free
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import anthropic
import httpx2
from llmdesk.cassette import Cassette
from llmdesk.client import make_client

from docex.batch import SharedLedger, run_folder
from docex.evals import format_report, load_labels, score
from docex.extract import extract

REPO = Path(__file__).resolve().parents[2]


def kind_of(path: Path) -> str:
    """Our files are named bol-*.txt and claim-*.txt. Real inboxes need a classifier
    (Week 12's triage, pointed at document types): that's a stretch goal."""
    prefix = path.name.split("-")[0]
    if prefix not in {"bol", "claim"}:
        sys.exit(f"can't tell what {path.name} is; name it bol-*.txt or claim-*.txt")
    return prefix


def ledger() -> SharedLedger:
    return SharedLedger(
        os.environ.get("DOCEX_LEDGER", str(REPO / "ledger.sqlite")),
        daily_budget=float(os.environ.get("DOCEX_DAILY_BUDGET", "2.00")),
    )


def cmd_extract(args: argparse.Namespace) -> None:
    path = Path(args.file)
    result = extract(make_client(), ledger(), path, args.kind or kind_of(path))
    print(json.dumps(result.data(), indent=2, ensure_ascii=False))
    print(
        f"\nstatus: {result.status}   attempts: {result.attempts}   "
        f"models: {', '.join(result.models)}   ${result.cost:.4f}"
    )
    for reason in result.reasons:
        print(f"  - {reason}")


def cmd_run(args: argparse.Namespace) -> None:
    client, book = make_client(), ledger()
    paths = sorted(p for p in Path(args.folder).iterdir() if p.suffix in {".txt", ".pdf"})
    results = run_folder(
        paths, lambda p: extract(client, book, p, kind_of(p)), Path(args.out), workers=args.workers
    )
    counts = {s: sum(r.status == s for r in results) for s in ("ok", "review", "failed")}
    print(f"{len(results)} documents: {counts}; ${sum(r.cost for r in results):.4f}")
    print(f"results in {args.out}/results.jsonl, review queue in {args.out}/review.csv")


def cmd_eval(args: argparse.Namespace) -> None:
    path = Path(args.cassette or REPO / "cassettes" / "eval.json")
    cassette = Cassette(path, mode="record" if args.record else "replay")
    client = make_client(
        http_client=httpx2.Client(transport=cassette), max_retries=3 if args.record else 0
    )
    book = ledger()
    docs = REPO / "data" / "docs"
    try:
        report = score(
            load_labels(REPO / "data" / "labels"),
            lambda label: extract(client, book, docs / label["doc"], label["kind"]),
        )
    except anthropic.APIConnectionError as exc:
        sys.exit(f"eval stopped: {exc.__cause__ or exc}")
    print(format_report("docex", report))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="docex", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("extract", help="extract one document")
    p.add_argument("file")
    p.add_argument("--kind", choices=["bol", "claim"])
    p.set_defaults(func=cmd_extract)
    p = sub.add_parser("run", help="extract a folder")
    p.add_argument("folder")
    p.add_argument("--out", default="results")
    p.add_argument("--workers", type=int, default=4)
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("eval", help="score against data/labels")
    p.add_argument("--record", action="store_true")
    p.add_argument("--cassette")
    p.set_defaults(func=cmd_eval)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
