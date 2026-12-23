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
from datetime import date
from pathlib import Path

import anthropic
import httpx2
from llmdesk.cassette import Cassette
from llmdesk.client import make_client
from llmdesk.costs import Ledger

from kb.access import PUBLIC, STAFF, Viewer
from kb.answer import answer
from kb.embed import CachedEmbedder, Embedder, HashEmbedder, VoyageEmbedder
from kb.evals import (
    format_answers,
    format_retrieval,
    leak_rate,
    load_questions,
    score_answers,
    score_retrieval,
)
from kb.incremental import sync
from kb.index import VectorIndex
from kb.ingest import chunk_docs, load_docs
from kb.rerank import LLMReranker, Reranker, VoyageReranker
from kb.retriever import CONFIGS, Retriever
from kb.rewrite import rewrite_queries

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


def viewer_for(audience: str, as_of: str | None = None) -> Viewer:
    when = date.fromisoformat(as_of) if as_of else date.today()
    return Viewer(STAFF if audience == "internal" else PUBLIC, when)


def make_retriever(
    embedder: Embedder, reranker_name: str, client=None, ledger: Ledger | None = None
) -> Retriever:
    client = client or make_client()
    ledger = ledger or Ledger(REPO / "ledger.sqlite")
    reranker: Reranker | None = None
    if reranker_name == "voyage":
        reranker = VoyageReranker()
    elif reranker_name == "llm":
        reranker = LLMReranker(client, ledger)
    return Retriever(
        open_index(embedder),
        embedder,
        reranker=reranker,
        rewriter=lambda q: rewrite_queries(client, ledger, q),
    )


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


def cmd_eval_configs(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    retriever = make_retriever(embedder, args.reranker)
    questions = load_questions(REPO / "data" / "questions.jsonl")
    audience = {q["question"]: q["audience"] for q in questions}
    print(
        f"{'pipeline':<28} {'hit@5':>7} {'MRR':>6} {'stale MRR':>10} {'para hit':>9} {'leaks':>6}"
    )
    for config in CONFIGS:
        if (config.rerank and args.reranker == "none") or (config.rewrite and not args.rewrite):
            continue
        # Each question is asked by its own audience; the leak test asks as the public.
        report = score_retrieval(
            questions,
            lambda q, c=config: retriever.retrieve(q, viewer_for(audience[q], args.as_of), c),
            k=config.k,
        )
        leaks, _ = leak_rate(
            questions,
            lambda q, c=config: retriever.retrieve(q, viewer_for("public", args.as_of), c),
        )
        print(
            f"{config.name:<28} {report.hit_at_k:>7.1%} {report.mrr:>6.2f} "
            f"{report.by_kind['stale']['mrr']:>10.2f} "
            f"{report.by_kind['paraphrase']['hit']:>9.0%} {leaks:>6.0%}"
        )


def cmd_sync(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    _, report = sync(REPO / "kb", index_dir(embedder), embedder)
    print(
        f"added {report.added}, changed {report.changed}, removed {report.removed}, "
        f"unchanged {report.unchanged}; chunks embedded {report.chunks_embedded}, "
        f"reused {report.chunks_reused}"
    )


def pg_store(embedder: Embedder):
    import psycopg

    from kb.pgstore import PgVectorStore

    dsn = os.environ.get("KB_PG_DSN", "postgresql://shipfast:shipfast@localhost:5432/shipfast")
    conn = psycopg.connect(dsn, autocommit=True)
    return PgVectorStore(conn, dim=embedder.dim)


def cmd_pg_load(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    index = open_index(embedder)
    store = pg_store(embedder)
    store.setup()
    store.replace_docs(index.chunks, index.vectors)
    print(f"{store.count()} chunks in {store.table}")


def cmd_pg_search(args: argparse.Namespace) -> None:
    embedder = get_embedder(args.embedder)
    hits = pg_store(embedder).search(
        embedder.embed_query(args.query), args.k, viewer_for(args.as_ or "public", args.as_of)
    )
    for hit in hits:
        print(f"{hit.score:6.3f}  {hit.chunk.id:<45} {hit.chunk.text[:70]!r}")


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
    p.add_argument(
        "--as",
        dest="as_",
        choices=["public", "internal"],
        help="who is asking (turns on the Week 15 retriever)",
    )
    p.add_argument("--as-of", help="answer as of this date, YYYY-MM-DD")
    p.add_argument("--reranker", choices=["none", "voyage", "llm"], default="none")
    add("eval-retrieval", cmd_eval_retrieval, "hit@k, recall@k and MRR on data/questions")
    p = add("eval-answers", cmd_eval_answers, "abstention and citation quality")
    p.add_argument("--record", action="store_true")
    p.add_argument("--min-score", type=float)
    p = add("eval-configs", cmd_eval_configs, "compare retrieval pipelines")
    p.add_argument("--reranker", choices=["none", "voyage", "llm"], default="none")
    p.add_argument("--rewrite", action="store_true", help="include query rewriting (Haiku)")
    p.add_argument("--as-of", default="2026-12-01")
    add("sync", cmd_sync, "re-embed only documents that changed")
    add("pg-load", cmd_pg_load, "copy the index into PostgreSQL (pgvector)")
    p = add("pg-search", cmd_pg_search, "search the pgvector copy")
    p.add_argument("query")
    p.add_argument("--as", dest="as_", choices=["public", "internal"])
    p.add_argument("--as-of")
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
