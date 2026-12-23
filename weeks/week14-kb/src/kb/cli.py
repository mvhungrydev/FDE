"""kb: ShipFast's knowledge base.

kb index --embedder voyage            # chunk + embed kb/ into .kb_index/
kb search "claim deadline"            # top chunks with scores
kb ask "How long do I have to file a claim?"
kb eval-retrieval --embedder hash     # offline baseline
kb eval-retrieval --embedder voyage
kb eval-answers --record              # live answers with citations, recorded
kb eval-answers                       # replay
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import anthropic
import httpx2
from llmdesk.cassette import Cassette
from llmdesk.client import make_client
from llmdesk.costs import Ledger

from kb.answer import answer
from kb.embed import CachedEmbedder, Embedder, HashEmbedder, VoyageEmbedder
from kb.evals import (
    format_answers,
    format_retrieval,
    load_questions,
    score_answers,
    score_retrieval,
)
from kb.index import VectorIndex
from kb.ingest import chunk_docs, load_docs

REPO = Path(__file__).resolve().parents[2]
CACHE = REPO / ".kb_cache.sqlite"


def get_embedder(name: str) -> Embedder:
    if name == "hash":
        return HashEmbedder()
    return CachedEmbedder(VoyageEmbedder(), CACHE)  # every vector is paid for once


def index_dir(embedder: Embedder) -> Path:
    return REPO / ".kb_index" / embedder.name


def build_index(embedder: Embedder) -> VectorIndex:
    index = VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), embedder)
    index.save(index_dir(embedder))
    return index


def open_index(embedder: Embedder) -> VectorIndex:
    folder = index_dir(embedder)
    return VectorIndex.load(folder, embedder) if folder.exists() else build_index(embedder)


def cmd_index(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    index = build_index(embedder)
    print(f"{len(index.chunks)} chunks embedded with {embedder.name} -> {index_dir(embedder)}")
    if isinstance(embedder, CachedEmbedder):
        print(f"cache: {embedder.hits} reused, {embedder.misses} newly embedded")


def cmd_search(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    for hit in open_index(embedder).search(embedder.embed_query(args.query), k=args.k):
        print(f"{hit.score:6.3f}  {hit.chunk.id:<45} {hit.chunk.text[:70]!r}")


def cmd_ask(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    result = answer(
        make_client(),
        Ledger(REPO / "ledger.sqlite"),
        args.question,
        open_index(embedder),
        embedder,
        k=args.k,
        min_score=args.min_score,
    )
    print(result.text)
    for n, cite in enumerate(result.citations, start=1):
        print(f'  [{n}] {cite.title}\n      "{cite.cited_text[:150]}"')
    print(f"\n(${result.cost:.4f}; top score {result.hits[0].score:.3f})" if result.hits else "")


def cmd_eval_retrieval(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    index = open_index(embedder)
    report = score_retrieval(
        load_questions(REPO / "data" / "questions.jsonl"),
        lambda q: index.search(embedder.embed_query(q), k=args.k),
        k=args.k,
    )
    print(format_retrieval(embedder.name, report))


def cmd_eval_answers(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    index = open_index(embedder)
    cassette = Cassette(
        REPO / "cassettes" / f"answers-{embedder.name}.json",
        mode="record" if args.record else "replay",
    )
    client = make_client(
        http_client=httpx2.Client(transport=cassette), max_retries=3 if args.record else 0
    )
    ledger = Ledger(os.environ.get("KB_LEDGER", str(REPO / "ledger.sqlite")))
    sections = {c.id: (c.doc_id, c.section) for c in index.chunks}
    try:
        report = score_answers(
            load_questions(REPO / "data" / "questions.jsonl"),
            lambda q: answer(
                client, ledger, q, index, embedder, k=args.k, min_score=args.min_score
            ),
            lambda chunk_id: sections.get(chunk_id, ("?", "?")),
        )
    except anthropic.APIConnectionError as exc:
        sys.exit(f"eval stopped: {exc.__cause__ or exc}")
    print(format_answers(report))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="kb", description="ShipFast knowledge base")
    sub = parser.add_subparsers(dest="command", required=True)

    def add(name, func, help_):
        p = sub.add_parser(name, help=help_)
        p.add_argument(
            "--embedder", choices=["hash", "voyage"], default=os.environ.get("KB_EMBEDDER", "hash")
        )
        p.add_argument("-k", type=int, default=5)
        p.set_defaults(func=func)
        return p

    add("index", cmd_index, "chunk and embed the knowledge base")
    add("search", cmd_search, "show the top chunks for a query").add_argument("query")
    p = add("ask", cmd_ask, "answer a question with citations")
    p.add_argument("question")
    p.add_argument("--min-score", type=float)
    add("eval-retrieval", cmd_eval_retrieval, "hit@k, recall@k and MRR on data/questions")
    p = add("eval-answers", cmd_eval_answers, "abstention and citation quality")
    p.add_argument("--record", action="store_true")
    p.add_argument("--min-score", type=float)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
