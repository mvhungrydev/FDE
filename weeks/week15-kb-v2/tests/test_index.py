import numpy as np
import pytest

from kb.embed import HashEmbedder
from kb.index import EmbedderMismatch, VectorIndex
from kb.ingest import chunk_docs, load_docs
from tests.fakes import REPO


@pytest.fixture(scope="module")
def built():
    emb = HashEmbedder()
    return VectorIndex.build(chunk_docs(load_docs(REPO / "kb")), emb), emb


def test_search_orders_by_score(built):
    index, emb = built
    hits = index.search(emb.embed_query("fuel surcharge diesel price"), k=4)
    assert hits[0].chunk.id == "billing-disputes#fuel-surcharge"
    assert [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_filters_apply_before_ranking(built):
    index, emb = built
    q = emb.embed_query("how much is a liftgate")
    hits = index.search(q, k=3, where=lambda c: c.meta["audience"] == "public")
    assert all(h.chunk.meta["audience"] == "public" for h in hits)
    assert index.search(q, k=50, where=lambda c: c.doc_id == "faq")[-1].chunk.doc_id == "faq"
    assert len(index.search(q, k=50, where=lambda c: c.doc_id == "faq")) == 4
    assert index.search(q, k=3, where=lambda c: False) == []


def test_save_load_and_mismatch(built, tmp_path):
    index, emb = built
    index.save(tmp_path)
    loaded = VectorIndex.load(tmp_path, emb)
    assert loaded.chunks == index.chunks and np.array_equal(loaded.vectors, index.vectors)
    other = type("Other", (), {"name": "voyage-4-1024", "dim": 1024})()
    with pytest.raises(EmbedderMismatch, match="rebuild"):
        VectorIndex.load(tmp_path, other)
