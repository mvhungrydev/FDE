import shutil
from datetime import date

import numpy as np
import psycopg
import pytest

from kb.access import PUBLIC, STAFF, Viewer
from kb.embed import HashEmbedder
from kb.evals import leak_rate, load_questions, score_retrieval
from kb.incremental import sync
from kb.index import VectorIndex
from kb.ingest import chunk_docs, load_docs
from kb.rerank import VoyageReranker
from kb.retriever import CONFIGS, Config, Retriever
from tests.fakes import REPO, FakeVoyageReranker

EMB = HashEmbedder()
QUESTIONS = load_questions(REPO / "data" / "questions.jsonl")
LATE_2026 = date(2026, 12, 1)


@pytest.fixture(scope="module")
def retriever():
    index = VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), EMB)
    rewrites = []
    r = Retriever(
        index,
        EMB,
        reranker=VoyageReranker(client=FakeVoyageReranker()),
        rewriter=lambda q: rewrites.append(q) or [q, "concealed damage deadline"],
    )
    r.rewrites = rewrites
    return r


def run(retriever, config):
    audience = {q["question"]: q["audience"] for q in QUESTIONS}
    return score_retrieval(
        QUESTIONS,
        lambda q: retriever.retrieve(
            q, Viewer(STAFF if audience[q] == "internal" else PUBLIC, LATE_2026), config
        ),
        k=5,
    )


def test_filters_fix_stale_answers_and_leaks(retriever):
    unfiltered, filtered = run(retriever, CONFIGS[0]), run(retriever, CONFIGS[1])
    assert unfiltered.by_kind["stale"]["mrr"] < 0.3 < 0.7 < filtered.by_kind["stale"]["mrr"]
    public = Viewer(PUBLIC, LATE_2026)
    leaks, _ = leak_rate(QUESTIONS, lambda q: retriever.retrieve(q, public, CONFIGS[0]))
    assert leaks == 1.0
    leaks, _ = leak_rate(QUESTIONS, lambda q: retriever.retrieve(q, public, CONFIGS[1]))
    assert leaks == 0.0


def test_measured_offline_numbers(retriever):
    # These are the numbers in the Week 15 lesson (hash embedder, k=5, as of 2026-12-01).
    vector, bm25, hybrid = (run(retriever, c) for c in CONFIGS[1:4])
    assert (round(vector.hit_at_k, 3), round(vector.mrr, 2)) == (1.0, 0.81)
    assert (round(bm25.mrr, 2), round(hybrid.mrr, 2)) == (0.90, 0.90)


def test_time_travel(retriever):
    q = "How many days do I have to file a damage claim?"
    config = Config("t", bm25=True)
    march = retriever.retrieve(q, Viewer(PUBLIC, date(2026, 3, 1)), config)
    december = retriever.retrieve(q, Viewer(PUBLIC, LATE_2026), config)
    assert {h.chunk.doc_id for h in march} >= {"claims-2025"} and "claims-2026" not in {
        h.chunk.doc_id for h in march
    }
    assert "claims-2025" not in {h.chunk.doc_id for h in december}


def test_rewrite_and_rerank_stages_run(retriever):
    config = Config("all", bm25=True, rerank=True, rewrite=True, k=3)
    hits = retriever.retrieve(
        "We found broken items after the driver left", Viewer(PUBLIC, LATE_2026), config
    )
    assert len(hits) == 3 and retriever.rewrites[-1].startswith("We found")


class CountingEmbedder(HashEmbedder):
    def __init__(self):
        super().__init__()
        self.embedded = 0

    def embed_documents(self, texts):
        self.embedded += len(texts)
        return super().embed_documents(texts)


def test_incremental_sync(tmp_path):
    kb, state = tmp_path / "kb", tmp_path / "state"
    shutil.copytree(REPO / "kb", kb)
    emb = CountingEmbedder()
    index, report = sync(kb, state, emb)
    assert report.chunks_embedded == 59 and len(report.added) == 16
    _, report = sync(kb, state, emb)
    assert report.chunks_embedded == 0 and report.unchanged == 16
    faq = kb / "faq.md"
    faq.write_text(faq.read_text().replace("18 months", "24 months"))
    (kb / "sops" / "liftgate.md").unlink()
    updated, report = sync(kb, state, emb)
    assert report.changed == ["faq"] and report.removed == ["liftgate"]
    assert report.chunks_embedded == 4 and report.chunks_reused == 59 - 4 - 3
    assert "24 months" in next(c.text for c in updated.chunks if c.id.startswith("faq#can-i"))
    old = dict(zip((c.id for c in index.chunks), index.vectors, strict=True))
    for chunk, vector in zip(updated.chunks, updated.vectors, strict=True):
        if chunk.doc_id not in {"faq"}:
            assert np.array_equal(old[chunk.id], vector)  # reused, not re-embedded


def pg_connection():
    try:
        conn = psycopg.connect(
            "postgresql://shipfast:shipfast@localhost:5432/shipfast",
            autocommit=True,
            connect_timeout=3,
        )
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc}")
    if conn.execute("SELECT 1 FROM pg_extension WHERE extname = 'vector'").fetchone() is None:
        pytest.skip("pgvector not installed: CREATE EXTENSION vector; as a superuser")
    return conn


@pytest.mark.pg
def test_pgvector_store_matches_numpy():
    from kb.pgstore import PgVectorStore

    conn = pg_connection()
    index = VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), EMB)
    store = PgVectorStore(conn, table="kb_chunks_test", dim=EMB.dim)
    conn.execute("DROP TABLE IF EXISTS kb_chunks_test")
    store.setup()
    store.replace_docs(index.chunks, index.vectors)
    store.replace_docs(index.chunks, index.vectors)  # idempotent
    assert store.count() == 59
    retriever = Retriever(index, EMB)
    q = "How many days do I have to file a damage claim?"
    for viewer in (
        Viewer(PUBLIC, LATE_2026),
        Viewer(PUBLIC, date(2026, 3, 1)),
        Viewer(STAFF, LATE_2026),
    ):
        pg = [h.chunk.id for h in store.search(EMB.embed_query(q), 5, viewer)]
        local = [h.chunk.id for h in retriever.retrieve(q, viewer, Config("v", k=5))]
        assert pg == local
    store.delete_docs(["claims-2025"])
    assert store.count() == 59 - 4
    conn.execute("DROP TABLE kb_chunks_test")
