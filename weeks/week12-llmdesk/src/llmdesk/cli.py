"""llmdesk: ShipFast ticket triage from the command line.

llmdesk ask "Explain demurrage in two sentences"     # stream an answer
llmdesk triage "Where is SH-0007147? ..."            # classify + draft a reply
llmdesk eval --prompt v2 --record                     # run the golden set, recording
llmdesk eval --prompt v2                              # replay it: offline, free
llmdesk costs                                         # what you've spent
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

import anthropic
import httpx2

from llmdesk.cassette import Cassette
from llmdesk.client import FAST_MODEL, SMART_MODEL, make_client, stream
from llmdesk.costs import Ledger
from llmdesk.evals import format_report, load_cases, run_eval
from llmdesk.tools import ShipmentLookup
from llmdesk.triage import DATA, classify, draft_reply

REPO = DATA.parent


def ledger() -> Ledger:
    return Ledger(
        os.environ.get("LLMDESK_LEDGER", str(REPO / "ledger.sqlite")),
        daily_budget=float(os.environ.get("LLMDESK_DAILY_BUDGET", "2.00")),
    )


def cmd_ask(args: argparse.Namespace) -> None:
    reply = stream(
        make_client(),
        ledger(),
        purpose="ask",
        on_text=lambda piece: print(piece, end="", flush=True),
        model=args.model or SMART_MODEL,
        max_tokens=2000,
        messages=[{"role": "user", "content": args.question}],
    )
    print(f"\n\n[${reply.cost:.5f}, {reply.seconds:.1f}s]")


def cmd_triage(args: argparse.Namespace) -> None:
    client, book = make_client(), ledger()
    label = classify(client, book, args.ticket)
    print(f"topic: {label.topic}   priority: {label.priority}   (${label.cost:.5f})")
    lookup = ShipmentLookup(DATA / "shipments.json")
    run = draft_reply(client, book, args.ticket, lookup)
    print(f"\n{run.text}\n")
    print(f"[{run.turns} turns, tools: {run.tool_calls or 'none'}, ${run.cost:.5f}]")


def cmd_eval(args: argparse.Namespace) -> None:
    path = Path(args.cassette or REPO / "cassettes" / f"eval-{args.prompt}-{args.model}.json")
    cassette = Cassette(path, mode="record" if args.record else "replay")
    # Replay must fail fast on a miss: no retries (the SDK would retry a "connection error").
    client = make_client(
        http_client=httpx2.Client(transport=cassette), max_retries=3 if args.record else 0
    )
    cases = load_cases(DATA / "golden.jsonl")
    try:
        report = run_eval(
            cases,
            lambda text: classify(client, ledger(), text, prompt=args.prompt, model=args.model),
        )
    except anthropic.APIConnectionError as exc:
        sys.exit(f"eval stopped: {exc.__cause__ or exc}")
    print(format_report(f"prompt {args.prompt} on {args.model}", report))
    print(
        f"(cassette {path.name}: {cassette.hits} replayed, {len(cases) - cassette.hits} recorded)"
    )


def cmd_costs(_: argparse.Namespace) -> None:
    rows = ledger().summary()
    if not rows:
        print("No calls yet.")
    for r in rows:
        print(
            f"{r['day']} {r['model']:<20} {r['purpose']:<14} {r['calls']:>4} calls "
            f"in={r['input']} cache_w={r['cache_write']} cache_r={r['cache_read']} "
            f"out={r['output']}  ${r['cost']:.4f}  avg {r['avg_seconds']}s"
        )


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=os.environ.get("LLMDESK_LOG", "WARNING"))
    parser = argparse.ArgumentParser(prog="llmdesk", description="ShipFast ticket triage")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("ask", help="stream an answer to a question")
    p.add_argument("question")
    p.add_argument("--model")
    p.set_defaults(func=cmd_ask)
    p = sub.add_parser("triage", help="classify a ticket and draft a reply")
    p.add_argument("ticket")
    p.set_defaults(func=cmd_triage)
    p = sub.add_parser("eval", help="score a classifier prompt on the golden set")
    p.add_argument("--prompt", default="v2", choices=["v1", "v2"])
    p.add_argument("--model", default=FAST_MODEL)
    p.add_argument("--record", action="store_true", help="call the API and save responses")
    p.add_argument("--cassette")
    p.set_defaults(func=cmd_eval)
    p = sub.add_parser("costs", help="spending so far, by day, model and purpose")
    p.set_defaults(func=cmd_costs)
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
