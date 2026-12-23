from datetime import date

import pytest
from llmdesk.costs import Ledger

from kb.access import PUBLIC, STAFF, AccessPolicy, Viewer
from kb.bm25 import BM25Index
from kb.fusion import rrf
from kb.index import Hit
from kb.ingest import Chunk, chunk_docs, load_docs
from kb.rerank import LLMReranker, VoyageReranker
from kb.rewrite import rewrite_queries
from tests.fakes import REPO, FakeClaude, FakeVoyageReranker, json_message

CHUNKS = chunk_docs(load_docs(REPO / "kb"))
BY_ID = {c.id: c for c in CHUNKS}


def test_bm25_finds_exact_terms():
    bm25 = BM25Index(CHUNKS)
    assert bm25.search("Carta Porte CFDI", k=1)[0].chunk.id == "cross-border#documents"
    assert bm25.search("zzzz qqqq", k=5) == []
    assert bm25.idf("carta") > bm25.idf("shipment")  # rarer words weigh more


def test_bm25_length_normalisation():
    short = Chunk("a#x", "a", "A", "x", "liftgate fee")
    long = Chunk("b#x", "b", "B", "x", "liftgate fee " + "filler words here " * 30)
    bm25 = BM25Index([short, long])
    hits = bm25.search("liftgate", k=2)
    assert [h.chunk.id for h in hits] == ["a#x", "b#x"]


def test_rrf_rewards_agreement():
    a, b, c = (Chunk(f"{n}#s", n, n, "s", "t") for n in "abc")
    fused = rrf([[Hit(a, 9), Hit(b, 8)], [Hit(b, 0.9), Hit(c, 0.8)]])
    assert [h.chunk.id for h in fused] == ["b#s", "a#s", "c#s"]
    assert fused[0].score == pytest.approx(1 / 62 + 1 / 61)


@pytest.mark.parametrize(
    ("chunk_id", "viewer", "allowed"),
    [
        ("claims-2025#deadlines", Viewer(PUBLIC, date(2026, 3, 1)), True),  # still in force
        ("claims-2025#deadlines", Viewer(PUBLIC, date(2026, 8, 1)), False),  # replaced
        ("claims-2026#deadlines", Viewer(PUBLIC, date(2026, 3, 1)), False),  # not yet
        ("claims-2026#deadlines", Viewer(PUBLIC, date(2026, 8, 1)), True),
        ("lone-star-freight#rates-we-pay", Viewer(PUBLIC, date(2026, 8, 1)), False),
        ("lone-star-freight#rates-we-pay", Viewer(STAFF, date(2026, 8, 1)), True),
    ],
)
def test_access_policy(chunk_id, viewer, allowed):
    assert AccessPolicy(CHUNKS).allows(BY_ID[chunk_id], viewer) is allowed


def hits(*ids):
    return [Hit(BY_ID[i], 0.5) for i in ids]


def test_voyage_reranker():
    fake = FakeVoyageReranker()
    ranked = VoyageReranker(client=fake).rerank(
        "fuel surcharge diesel", hits("pickups#scheduling", "billing-disputes#fuel-surcharge"), 1
    )
    assert [h.chunk.id for h in ranked] == ["billing-disputes#fuel-surcharge"]
    assert fake.calls == [{"n": 2, "model": "rerank-3", "top_k": 1}]


def test_llm_reranker_orders_and_fills_gaps():
    fake = FakeClaude(
        lambda body: json_message(
            {
                "scores": [
                    {"n": 2, "relevance": 3},
                    {"n": 3, "relevance": 1},
                    {"n": 9, "relevance": 3},
                ]
            }
        )
    )
    candidates = hits(
        "pickups#scheduling",
        "billing-disputes#fuel-surcharge",
        "faq#overview" if "faq#overview" in BY_ID else "hazmat#paperwork",
    )
    ranked = LLMReranker(fake.client(), Ledger()).rerank("fuel?", candidates, 3)
    assert [h.score for h in ranked] == [3.0, 1.0, 0.0]  # n=1 missing -> 0; n=9 ignored
    assert ranked[0].chunk.id == "billing-disputes#fuel-surcharge"
    sent = fake.requests[0]
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert "[1] Pickups > Scheduling" in sent["messages"][0]["content"]


def test_llm_reranker_keeps_order_when_refused():
    fake = FakeClaude(lambda body: json_message(None, stop="refusal"))
    candidates = hits("pickups#scheduling", "billing-disputes#fuel-surcharge")
    ranked = LLMReranker(fake.client(), Ledger()).rerank("q", candidates, 2)
    assert [h.chunk.id for h in ranked] == ["pickups#scheduling", "billing-disputes#fuel-surcharge"]


def test_rewrite_dedupes_and_falls_back():
    q = "We found broken stuff after the driver left"
    fake = FakeClaude(
        lambda body: json_message(
            {
                "queries": [
                    "concealed damage reporting deadline",
                    q.upper(),
                    "concealed damage reporting deadline",
                    "claims deadlines",
                    "extra one",
                ]
            }
        )
    )
    assert rewrite_queries(fake.client(), Ledger(), q) == [
        q,
        "concealed damage reporting deadline",
        "claims deadlines",
    ]
    refused = FakeClaude(lambda body: json_message(None, stop="refusal"))
    assert rewrite_queries(refused.client(), Ledger(), q) == [q]
