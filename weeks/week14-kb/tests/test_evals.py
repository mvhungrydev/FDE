from llmdesk.costs import Ledger

from kb.answer import answer
from kb.embed import HashEmbedder
from kb.evals import load_questions, score_answers, score_retrieval
from kb.index import Hit, VectorIndex
from kb.ingest import Chunk, chunk_docs, load_docs
from tests.fakes import REPO, FakeClaude

QUESTIONS = load_questions(REPO / "data" / "questions.jsonl")


def chunk(doc, section):
    return Chunk(id=f"{doc}#{section}", doc_id=doc, doc_title=doc, section=section, text="t")


def test_metrics_by_hand():
    qs = [
        {"id": "a", "question": "a", "kind": "lookup", "relevant": [["d1", "s1"]]},
        {"id": "b", "question": "b", "kind": "multi", "relevant": [["d2", "s1"], ["d3", "s1"]]},
        {"id": "c", "question": "c", "kind": "lookup", "relevant": [["d9", "s9"]]},
    ]
    results = {
        "a": [chunk("d1", "s1")],
        "b": [chunk("x", "y"), chunk("d3", "s1")],
        "c": [chunk("x", "y")],
    }
    report = score_retrieval(qs, lambda q: [Hit(c, 1.0) for c in results[q]], k=5)
    assert report.hit_at_k == 2 / 3
    assert report.recall_at_k == (1 + 0.5 + 0) / 3
    assert report.mrr == (1 + 0.5 + 0) / 3
    assert report.by_kind["multi"]["recall"] == 0.5


def test_lexical_baseline_on_the_real_questions():
    emb = HashEmbedder()
    index = VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), emb)
    report = score_retrieval(QUESTIONS, lambda q: index.search(emb.embed_query(q), 5), k=5)
    assert report.n == 29
    assert report.hit_at_k > 0.9 and report.mrr > 0.65  # measured: 0.931 and 0.699
    assert report.by_kind["stale"]["mrr"] < 0.5  # the 2025 policy gets in the way


def test_answer_report():
    emb = HashEmbedder()
    index = VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), emb)
    client = FakeClaude().client()
    sections = {c.id: (c.doc_id, c.section) for c in index.chunks}
    report = score_answers(
        QUESTIONS, lambda q: answer(client, Ledger(), q, index, emb), lambda cid: sections[cid]
    )
    assert report.n == 32 and report.abstain_right == 32
    assert report.citations == 29 and 0 < report.citations_relevant < 29
