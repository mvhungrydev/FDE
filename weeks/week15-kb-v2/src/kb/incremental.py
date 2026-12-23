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
    # TODO 6: classify docs as added / changed / removed / unchanged against
    raise NotImplementedError("TODO 6")
