import pytest
from llmdesk.costs import Ledger

from kb.answer import NO_ANSWER, answer, search_result_blocks
from kb.embed import HashEmbedder
from kb.index import VectorIndex
from kb.ingest import chunk_docs, load_docs
from tests.fakes import REPO, FakeClaude

EMB = HashEmbedder()


@pytest.fixture(scope="module")
def index():
    return VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), EMB)


def test_search_result_blocks(index):
    hits = index.search(EMB.embed_query("late delivery credits table"), k=2)
    block = search_result_blocks(hits)[0]
    assert block["type"] == "search_result" and block["citations"] == {"enabled": True}
    assert block["source"] == f"kb://{hits[0].chunk.id}"
    assert "effective" in block["title"]
    assert len(block["content"]) >= 1 and all(b["type"] == "text" for b in block["content"])


def test_answer_with_citations(index):
    fake = FakeClaude()
    result = answer(
        fake.client(), Ledger(), "How much notice do you need for a pickup?", index, EMB
    )
    assert not result.abstained
    assert result.text == "Based on the policy: here is the answer. Again."
    assert len(result.citations) == 1  # the repeat is de-duplicated
    sent = fake.requests[0]
    assert sent["thinking"] == {"type": "disabled"}
    assert result.citations[0].source == sent["messages"][0]["content"][0]["source"]


def test_model_abstains(index):
    result = answer(FakeClaude().client(), Ledger(), "Do you ship to Alaska?", index, EMB)
    assert result.abstained and result.citations == [] and result.text == NO_ANSWER


def test_score_gate_skips_the_model(index):
    fake = FakeClaude()
    result = answer(fake.client(), Ledger(), "zebra quantum violin", index, EMB, min_score=0.5)
    assert result.abstained and fake.requests == []
