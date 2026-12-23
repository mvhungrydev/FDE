"""evalkit: evaluate ShipFast's assistant answers the way you'd defend in a review.

evalkit checks                         # free deterministic checks vs human labels
evalkit judge --system B --record      # LLM judge (live), recorded to cassettes/
evalkit judge --system B               # replay: offline and free
evalkit pairwise --record              # A against B, both orders
evalkit compare                        # is B really better? (bootstrap interval)
evalkit gate --system B                # CI: fail if quality fell below baseline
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
from llmdesk.client import FAST_MODEL, make_client
from llmdesk.costs import Ledger

from evalkit.agreement import agreement, format_agreement
from evalkit.checks import check
from evalkit.data import SCORE, load_rows
from evalkit.gate import check_gate
from evalkit.judge import judge
from evalkit.pairwise import compare, llm_ask
from evalkit.stats import bootstrap_diff

REPO = Path(__file__).resolve().parents[2]
ANSWERS = REPO / "data" / "answers.jsonl"
RESULTS = REPO / "results"


def client_for(name: str, record: bool) -> anthropic.Anthropic:
    cassette = Cassette(REPO / "cassettes" / f"{name}.json", mode="record" if record else "replay")
    return make_client(
        http_client=httpx2.Client(transport=cassette), max_retries=3 if record else 0
    )


def ledger() -> Ledger:
    return Ledger(os.environ.get("EVALKIT_LEDGER", str(REPO / "ledger.sqlite")))


def cmd_checks(_: argparse.Namespace) -> None:
    rows = load_rows(ANSWERS)
    for system in ("A", "B"):
        mine = [r for r in rows if r.system == system]
        passed = sum(check(r) == "pass" for r in mine)
        print(f"system {system}: {passed}/{len(mine)} pass the deterministic checks")
    human = ["pass" if r.human["correct"] == "correct" else "fail" for r in rows]
    print(
        format_agreement(
            "checks vs human ('correct' = pass)",
            agreement(human, [check(r) for r in rows]),
            ["pass", "fail"],
        )
    )


def judged_path(system: str, model: str) -> Path:
    return RESULTS / f"judged-{system}-{model}.jsonl"


def cmd_judge(args: argparse.Namespace) -> None:
    rows = load_rows(ANSWERS, args.system)
    client, book = client_for(f"judge-{args.system}-{args.model}", args.record), ledger()
    try:
        verdicts = [judge(client, book, r, model=args.model) for r in rows]
    except anthropic.APIConnectionError as exc:
        sys.exit(f"judge stopped: {exc.__cause__ or exc}")
    RESULTS.mkdir(exist_ok=True)
    with judged_path(args.system, args.model).open("w") as handle:
        for r, v in zip(rows, verdicts, strict=True):
            handle.write(
                json.dumps(
                    {
                        "id": r.id,
                        "correct": v.correct,
                        "faithful": v.faithful,
                        "reasoning": v.reasoning,
                    }
                )
                + "\n"
            )
    print(
        format_agreement(
            f"judge ({args.model}) vs human: correctness",
            agreement([r.human["correct"] for r in rows], [v.correct for v in verdicts]),
            ["correct", "partial", "incorrect"],
        )
    )
    print(
        format_agreement(
            "judge vs human: faithfulness",
            agreement(
                [str(r.human["faithful"]) for r in rows], [str(v.faithful) for v in verdicts]
            ),
            ["True", "False"],
        )
    )
    print(f"cost ${sum(v.cost for v in verdicts):.4f}")
    for r, v in zip(rows, verdicts, strict=True):
        if v.correct != r.human["correct"] or v.faithful != r.human["faithful"]:
            print(
                f"  {r.id}: human {r.human['correct']}/{r.human['faithful']}, judge "
                f"{v.correct}/{v.faithful}: {v.reasoning[:150]}"
            )


def cmd_pairwise(args: argparse.Namespace) -> None:
    rows = load_rows(ANSWERS)
    a = {r.id: r for r in rows if r.system == "A"}
    pairs = [(a[r.id], r) for r in rows if r.system == "B" and r.answer != a[r.id].answer]
    ask = llm_ask(client_for(f"pairwise-{args.model}", args.record), ledger(), args.model)
    try:
        report = compare(pairs, ask)
    except anthropic.APIConnectionError as exc:
        sys.exit(f"pairwise stopped: {exc.__cause__ or exc}")
    print(f"{len(pairs)} questions where A and B differ: {dict(report.wins)}")
    print(f"position bias (verdict flipped with the order): {report.position_bias:.0%}")
    print("\n".join(report.details))


def scores(system: str, source: str, model: str) -> list[float]:
    rows = load_rows(ANSWERS, system)
    if source == "human":
        return [SCORE[r.human["correct"]] for r in rows]
    judged = {
        j["id"]: j for j in map(json.loads, judged_path(system, model).read_text().splitlines())
    }
    return [SCORE[judged[r.id]["correct"]] for r in rows]


def cmd_compare(args: argparse.Namespace) -> None:
    a, b = scores("A", args.source, args.model), scores("B", args.source, args.model)
    interval = bootstrap_diff(a, b)
    print(f"mean score ({args.source}): A {sum(a) / len(a):.3f}, B {sum(b) / len(b):.3f}")
    print(
        f"B - A = {interval.diff:+.3f}, 95% interval [{interval.low:+.3f}, "
        f"{interval.high:+.3f}]: "
        + ("a real difference" if interval.significant else "not shown to be different")
    )


def metrics_for(system: str, model: str) -> dict[str, float]:
    rows = load_rows(ANSWERS, system)
    metrics = {"check_pass_rate": sum(check(r) == "pass" for r in rows) / len(rows)}
    path = judged_path(system, model)
    if path.exists():
        judged = [json.loads(line) for line in path.read_text().splitlines()]
        metrics["judge_correct_rate"] = sum(SCORE[j["correct"]] for j in judged) / len(judged)
        metrics["judge_faithful_rate"] = sum(j["faithful"] for j in judged) / len(judged)
    return metrics


def cmd_gate(args: argparse.Namespace) -> None:
    current = metrics_for(args.system, args.model)
    print("this run: " + ", ".join(f"{k} {v:.3f}" for k, v in current.items()))
    failures = check_gate(current, REPO / "baseline.json")
    if failures:
        sys.exit("GATE FAILED\n" + "\n".join(f"  {f}" for f in failures))
    print("gate passed")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="evalkit", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("checks").set_defaults(func=cmd_checks)
    for name, func in (("judge", cmd_judge), ("pairwise", cmd_pairwise)):
        p = sub.add_parser(name)
        p.add_argument("--record", action="store_true")
        p.add_argument("--model", default=FAST_MODEL)
        if name == "judge":
            p.add_argument("--system", choices=["A", "B"], required=True)
        p.set_defaults(func=func)
    p = sub.add_parser("compare")
    p.add_argument("--source", choices=["human", "judge"], default="human")
    p.add_argument("--model", default=FAST_MODEL)
    p.set_defaults(func=cmd_compare)
    p = sub.add_parser("gate")
    p.add_argument("--system", choices=["A", "B"], default="B")
    p.add_argument("--model", default=FAST_MODEL)
    p.set_defaults(func=cmd_gate)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
