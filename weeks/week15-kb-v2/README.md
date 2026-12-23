# kb v0.2: Week 15 starter

Week 14 built a knowledge base that works on a demo. This week makes it work for a
company: keyword plus vector search, rank fusion, reranking, query rewriting, access
rules (internal documents, superseded policies, time travel), incremental indexing,
and the same index in PostgreSQL with pgvector. Every stage can be switched off, so
`kb eval-configs` shows what each one is worth.

The pack includes a reference copy of the Week 14 code. Keep your own if you prefer
and copy in the new files: `bm25.py`, `fusion.py`, `access.py`, `rerank.py`,
`rewrite.py`, `retriever.py`, `incremental.py`, `pgstore.py`, plus the changes in
`answer.py`, `evals.py` and `cli.py`.

## Setup (Mac or WSL)

```bash
uv sync
uv run pytest -q           # starter: 17 failed, 24 passed

# pgvector, once (the pg test is skipped until it's installed):
brew install pgvector                                   # Mac
sudo apt install postgresql-16-pgvector                 # WSL (Ubuntu 24.04)
psql -d shipfast -c "CREATE EXTENSION vector;"          # as a superuser
```

## Your eight TODOs

| TODO | File | What |
| --- | --- | --- |
| 1 | `bm25.py` `BM25Index.scores` | keyword ranking from scratch |
| 2 | `fusion.py` `rrf` | reciprocal rank fusion |
| 3 | `access.py` `AccessPolicy.allows` | audience, effective dates, superseded documents |
| 4 | `rerank.py` `LLMReranker.rerank` | parse scores, robust ordering |
| 5 | `retriever.py` `Retriever.retrieve` | the whole pipeline, stage by stage |
| 6 | `incremental.py` `sync` | re-embed only what changed |
| 7 | `pgstore.py` `PgVectorStore.search` | the access rules in SQL |
| 8 | `evals.py` `leak_rate` | internal documents must never reach the public |

## Commands

```bash
uv run kb eval-configs --embedder hash                     # offline
uv run kb eval-configs --embedder voyage --reranker voyage --rewrite
uv run kb ask "How long do I have to file a claim?" --as public --embedder voyage
uv run kb ask "How long do I have to file a claim?" --as public --as-of 2026-03-01 --embedder voyage
uv run kb sync --embedder voyage
uv run kb pg-load --embedder voyage && uv run kb pg-search "liftgate" --as public --embedder voyage
```
