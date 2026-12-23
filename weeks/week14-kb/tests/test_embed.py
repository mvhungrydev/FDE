import numpy as np

from kb.embed import CachedEmbedder, HashEmbedder, VoyageEmbedder, tokens
from tests.fakes import FakeVoyage


def test_tokens():
    assert tokens("The claims were filed, deadlines passed!") == [
        "claim",
        "were",
        "fil",
        "deadlin",
        "pass",
    ]


def test_hash_embedder_is_deterministic_and_lexical():
    emb = HashEmbedder()
    docs = emb.embed_documents(
        ["Claims must be filed within 9 days of delivery.", "Pickups need 24 hours notice."]
    )
    q = emb.embed_query("deadline to file claims")
    assert np.allclose(np.linalg.norm(docs, axis=1), 1.0)
    assert q @ docs[0] > q @ docs[1]
    assert np.array_equal(emb.embed_query("x y"), HashEmbedder().embed_query("x y"))


def test_voyage_batches_and_input_types():
    fake = FakeVoyage()
    emb = VoyageEmbedder(model="voyage-4", dim=256, client=fake)
    vectors = emb.embed_documents([f"text {i}" for i in range(300)])
    assert vectors.shape == (300, 256)
    assert [c["n"] for c in fake.calls] == [128, 128, 44]
    assert {c["input_type"] for c in fake.calls} == {"document"}
    emb.embed_query("where is my shipment")
    assert fake.calls[-1]["input_type"] == "query" and emb.total_tokens > 0


def test_cache_pays_once(tmp_path):
    fake = FakeVoyage()
    emb = CachedEmbedder(VoyageEmbedder(dim=256, client=fake), tmp_path / "c.sqlite")
    first = emb.embed_documents(["a", "b", "c"])
    again = CachedEmbedder(VoyageEmbedder(dim=256, client=fake), tmp_path / "c.sqlite")
    second = again.embed_documents(["c", "a", "new"])
    assert len(fake.calls) == 2 and fake.calls[1]["n"] == 1  # only "new" was embedded
    assert np.allclose(second[0], first[2]) and again.hits == 2
    again.embed_query("a")  # queries are cached apart
    assert fake.calls[-1]["input_type"] == "query"
