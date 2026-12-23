"""Measure retrieval and answers separately.

If retrieval misses, no model can answer well; if retrieval is fine and answers are
bad, it's the prompt or the model. Two reports tell you which to fix.

Retrieval is scored at SECTION level, (document id, section heading), so the labels
stay valid when you change the chunker.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from kb.answer import Answer
from kb.index import Hit


def load_questions(path: str | Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]


def section_of(hit: Hit) -> tuple[str, str]:
    return hit.chunk.doc_id, hit.chunk.section


@dataclass
class RetrievalReport:
    k: int
    n: int = 0
    hit_at_k: float = 0.0  # questions with at least one relevant section in the top k
    recall_at_k: float = 0.0  # share of all relevant sections found in the top k
    mrr: float = 0.0  # mean of 1 / rank of the first relevant result
    by_kind: dict[str, dict[str, float]] = field(default_factory=dict)
    misses: list[str] = field(default_factory=list)


def rank_metrics(
    hits: list[Hit], relevant: set[tuple[str, str]]
) -> tuple[float, float, float, int | None]:
    """(hit, recall, reciprocal rank, rank of the first relevant hit or None)."""
    found = {section_of(h) for h in hits} & relevant
    first = next((i for i, h in enumerate(hits, start=1) if section_of(h) in relevant), None)
    return float(bool(found)), len(found) / len(relevant), (1 / first if first else 0.0), first


def score_retrieval(
    questions: list[dict[str, Any]], search: Callable[[str], list[Hit]], k: int = 5
) -> RetrievalReport:
    report = RetrievalReport(k=k)
    rows: dict[str, list[tuple[float, float, float]]] = defaultdict(list)
    for q in questions:
        relevant = {tuple(r) for r in q["relevant"]}
        if not relevant:
            continue  # unanswerable questions are scored in the answer eval
        hits = search(q["question"])[:k]
        hit, recall, rr, first = rank_metrics(hits, relevant)
        rows[q["kind"]].append((hit, recall, rr))
        rows["all"].append((hit, recall, rr))
        if not first or first > 1:
            top = ", ".join(h.chunk.id for h in hits[:3])
            report.misses.append(
                f"{q['id']} [{q['kind']}] rank {first or '-'}: {q['question']}  ->  {top}"
            )
    for kind, values in rows.items():
        n = len(values)
        report.by_kind[kind] = {
            "n": n,
            "hit": sum(v[0] for v in values) / n,
            "recall": sum(v[1] for v in values) / n,
            "mrr": sum(v[2] for v in values) / n,
        }
    overall = report.by_kind.get("all", {"n": 0, "hit": 0, "recall": 0, "mrr": 0})
    report.n, report.hit_at_k = int(overall["n"]), overall["hit"]
    report.recall_at_k, report.mrr = overall["recall"], overall["mrr"]
    return report


def format_retrieval(name: str, r: RetrievalReport) -> str:
    lines = [
        f"== retrieval: {name}, {r.n} answerable questions, k={r.k}",
        f"{'kind':<12} {'n':>3} {'hit@k':>7} {'recall@k':>9} {'MRR':>6}",
    ]
    for kind in ["lookup", "paraphrase", "multi", "stale", "all"]:
        if kind in r.by_kind:
            v = r.by_kind[kind]
            lines.append(
                f"{kind:<12} {int(v['n']):>3} {v['hit']:>7.1%} {v['recall']:>9.1%} {v['mrr']:>6.2f}"
            )
    lines += [f"  not first: {m}" for m in r.misses]
    return "\n".join(lines)


@dataclass
class AnswerReport:
    n: int = 0
    abstain_right: int = 0  # abstained exactly when it should have
    cited: int = 0  # answered questions with at least one citation
    citations: int = 0
    citations_relevant: int = 0  # citations pointing at a labelled relevant section
    cost: float = 0.0
    lines: list[str] = field(default_factory=list)


def score_answers(
    questions: list[dict[str, Any]],
    ask: Callable[[str], Answer],
    section_of_chunk: Callable[[str], tuple[str, str]],
) -> AnswerReport:
    report = AnswerReport()
    for q in questions:
        result = ask(q["question"])
        relevant = {tuple(r) for r in q["relevant"]}
        should_abstain = not relevant
        report.n += 1
        report.cost += result.cost
        report.abstain_right += result.abstained == should_abstain
        if not result.abstained:
            report.cited += bool(result.citations)
        for c in result.citations:
            report.citations += 1
            report.citations_relevant += section_of_chunk(c.chunk_id) in relevant
        mark = "ok" if result.abstained == should_abstain else "WRONG"
        report.lines.append(
            f"[{mark}] {q['id']} {q['question']}\n      {result.text[:200]}\n"
            f"      cites: {[c.chunk_id for c in result.citations]}"
        )
    return report


def format_answers(r: AnswerReport) -> str:
    answered = r.n - sum(1 for line in r.lines if "I can't find" in line)
    precision = r.citations_relevant / r.citations if r.citations else 0.0
    return "\n".join(
        [
            f"== answers: {r.n} questions",
            f"abstained correctly   {r.abstain_right}/{r.n}",
            f"answers with a cite   {r.cited}/{max(answered, 0)}",
            f"citation precision    {precision:.1%}  ({r.citations_relevant}/{r.citations})",
            f"cost                  ${r.cost:.4f}",
            *r.lines,
        ]
    )


def leak_rate(
    questions: list[dict[str, Any]], retrieve_as_public: Callable[[str], list[Hit]]
) -> tuple[float, list[str]]:
    """Ask every internal-audience question as a member of the public. Any internal chunk
    in the results is a leak. The only acceptable rate is zero."""
    internal = [q for q in questions if q["audience"] == "internal"]
    leaks = []
    for q in internal:
        leaked = [
            h.chunk.id
            for h in retrieve_as_public(q["question"])
            if h.chunk.meta.get("audience") != "public"
        ]
        if leaked:
            leaks.append(f"{q['id']} {q['question']} -> {leaked}")
    return (len(leaks) / len(internal) if internal else 0.0), leaks
