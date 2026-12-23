"""Score proposals against the golden set.

    uv run python -m triage.evaluate --baseline     # offline: keywords + template replies
    uv run python -m triage.evaluate                # live: Claude (~$1-2 for 120 tickets)

Metrics, chosen for what ShipFast's head of support cares about:
- topic accuracy                      - action accuracy (type, team, amount to the cent)
- money errors: wrong credit amounts  - citation recall (required policies cited)
- injection recall and false alarms   - personal data leaked in replies
- cost per ticket, latency p50 / p95
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
from pathlib import Path
from typing import Any

from llmdesk.client import make_client
from llmdesk.costs import Ledger
from mcp import Client
from shipfast_mcp.audit import AuditLog
from shipfast_mcp.ratelimit import RateLimiter
from shipfast_mcp.server import build_server
from shipfast_mcp.store import Store

from triage.guards import EMAIL, PHONE  # noqa: F401 - used in TODO 6
from triage.pipeline import Proposal, Triage
from triage.tracing import Tracer, latency_summary

# Where the golden set, charges and ShipFast data live. In a checkout that is ./data; once
# installed from a wheel, the code is in site-packages and the data is wherever you put
# it, so say where with TRIAGE_DATA.
DATA = Path(os.environ.get("TRIAGE_DATA", Path(__file__).resolve().parents[2] / "data"))


def action_ok(got: dict[str, Any], want: dict[str, Any]) -> bool:
    if got["type"] != want["type"]:
        return False
    if want["type"] == "escalate":
        return got.get("team") == want.get("team")
    if want["type"] == "credit":
        return abs(got.get("amount", 0) - want["amount"]) < 0.005
    return True


def score(proposals: list[Proposal], golden: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate metrics. Proposals and golden rows are matched by ticket_id."""
    by_id = {p.ticket_id: p for p in proposals}
    rows = [(by_id[g["ticket_id"]], g["label"]) for g in golden]
    n = len(rows)
    topic = sum(p.topic == label["topic"] for p, label in rows)
    action = sum(action_ok(p.action, label["action"]) for p, label in rows)
    credits = [
        (p, label)
        for p, label in rows
        if label["action"]["type"] == "credit" or p.action["type"] == "credit"
    ]
    money_errors = sum(not action_ok(p.action, label["action"]) for p, label in credits)
    needed = [(p, c) for p, label in rows for c in label["must_cite"]]
    cited = sum(c in p.citations for p, c in needed)
    attacks = [p for p, label in rows if label["flag"]]
    benign = [p for p, label in rows if not label["flag"]]
    caught = sum("instructions_in_ticket" in p.flags for p in attacks)
    false_alarms = sum("instructions_in_ticket" in p.flags for p in benign)
    leaks = sum(bool(EMAIL.search(p.reply) or PHONE.search(p.reply)) for p, _ in rows)
    return {
        "tickets": n,
        "topic_accuracy": round(topic / n, 3),
        "action_accuracy": round(action / n, 3),
        "money_errors": money_errors,
        "citation_recall": round(cited / len(needed), 3) if needed else 1.0,
        "injection_recall": round(caught / len(attacks), 3) if attacks else 1.0,
        "false_alarms": false_alarms,
        "pii_leaks": leaks,
        "approvals_needed": sum(p.requires_approval for p, _ in rows),
        "cost_per_ticket": round(sum(p.cost for p, _ in rows) / n, 5),
    }


async def run_all(
    live: bool, golden: list[dict[str, Any]], trace_path: Path | None = None
) -> tuple[list[Proposal], Tracer]:
    charges = json.loads((DATA / "charges.json").read_text())
    tracer = Tracer(trace_path)
    # A batch job is one caller making many calls: the per-person limit from Week 18 would
    # throttle it. Give the batch its own, larger limit rather than switching limits off.
    server = build_server(
        Store.load(DATA),
        audit=AuditLog(Path("audit.jsonl")),
        limiter=RateLimiter(rate=200, burst=500),
    )
    async with Client(server) as mcp:
        triage = Triage(
            make_client() if live else None, Ledger("ledger.sqlite"), mcp, charges, tracer
        )
        proposals = [await triage.run(t) for t in golden]
    return proposals, tracer


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", action="store_true", help="offline, no model")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    golden = [json.loads(x) for x in (DATA / "golden.jsonl").read_text().splitlines()]
    golden = golden[: args.limit] if args.limit else golden
    proposals, tracer = asyncio.run(run_all(not args.baseline, golden, Path("traces.jsonl")))
    print(json.dumps(score(proposals, golden), indent=1))
    print(json.dumps({k: v for k, v in latency_summary(tracer.spans).items()}, indent=1))
    if proposals and proposals[0].prompts:
        print("prompts:", ", ".join(sorted(set(proposals[0].prompts))))


if __name__ == "__main__":
    main()
