"""Keep the index in step with the documents without re-embedding everything.

Each sync hashes every document. Unchanged documents keep their chunks and vectors;
new and changed ones are re-chunked and embedded; deleted ones disappear. A full
rebuild of 50,000 documents to fix one typo is slow, costly, and briefly leaves you
without an index. Sync costs what changed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np  # noqa: F401 - used in TODO 6

from kb.embed import Embedder
from kb.index import VectorIndex
from kb.ingest import Doc, chunk_docs, load_docs  # noqa: F401 - chunk_docs: TODO 6


def doc_hash(doc: Doc) -> str:
    payload = json.dumps({"meta": doc.meta, "body": doc.body}, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode()).hexdigest()


@dataclass
class SyncReport:
    added: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    unchanged: int = 0
    chunks_embedded: int = 0
    chunks_reused: int = 0


def sync(
    kb_folder: str | Path, state: str | Path, embedder: Embedder
) -> tuple[VectorIndex, SyncReport]:
    #             state/docs.json; reuse the old index's chunks and vectors for
    #             unchanged docs; chunk and embed only the rest; save index + hashes
    state = Path(state)
    manifest_path = state / "docs.json"
    previous: dict[str, str] = (
        json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    )
    old = VectorIndex.load(state, embedder) if (state / "manifest.json").exists() else None
    docs = load_docs(kb_folder)
    hashes = {d.id: doc_hash(d) for d in docs}
    report = SyncReport()
    report.added = sorted(set(hashes) - set(previous))
    report.removed = sorted(set(previous) - set(hashes))
    report.changed = sorted(d for d in hashes if d in previous and hashes[d] != previous[d])
    fresh = set(report.added) | set(report.changed)
    report.unchanged = len(hashes) - len(fresh)
    kept_chunks, kept_vectors = [], []
    if old is not None:
        for chunk, vector in zip(old.chunks, old.vectors, strict=True):
            if chunk.doc_id in hashes and chunk.doc_id not in fresh:
                kept_chunks.append(chunk)
                kept_vectors.append(vector)
    new_chunks = chunk_docs([d for d in docs if d.id in fresh or old is None])
    if old is None:
        report.added, report.unchanged = sorted(hashes), 0
    new_vectors = (
        embedder.embed_documents([c.embed_text for c in new_chunks])
        if new_chunks
        else np.zeros((0, embedder.dim), dtype=np.float32)
    )
    report.chunks_embedded, report.chunks_reused = len(new_chunks), len(kept_chunks)
    chunks = kept_chunks + new_chunks
    vectors = np.vstack(
        [
            np.asarray(kept_vectors, dtype=np.float32).reshape(-1, embedder.dim),
            np.asarray(new_vectors, dtype=np.float32),
        ]
    )
    order = sorted(range(len(chunks)), key=lambda i: chunks[i].id)  # stable on disk
    index = VectorIndex(embedder.name, [chunks[i] for i in order], vectors[order])
    index.save(state)
    manifest_path.write_text(json.dumps(hashes, indent=1, sort_keys=True))
    return index, report
