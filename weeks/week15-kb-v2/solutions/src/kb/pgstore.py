"""The same index in PostgreSQL with pgvector, for when a numpy file isn't enough.

What a database adds: many readers and writers at once, filters in SQL next to the
vectors, transactions (replace a document's chunks atomically), backups, and an HNSW
index for fast approximate search over millions of rows.

One-off setup, as a superuser:  CREATE EXTENSION vector;   (in the shipfast database)
"""

from __future__ import annotations

import json
from typing import Any

import numpy as np
from pgvector.psycopg import register_vector

from kb.access import Viewer
from kb.index import Hit
from kb.ingest import Chunk

DDL = """
CREATE TABLE IF NOT EXISTS {t} (
    id            text PRIMARY KEY,
    doc_id        text NOT NULL,
    doc_title     text NOT NULL,
    section       text NOT NULL,
    text          text NOT NULL,
    audience      text NOT NULL,
    effective     date NOT NULL,
    superseded_by text,
    meta          jsonb NOT NULL,
    embedding     vector({dim}) NOT NULL
);
CREATE INDEX IF NOT EXISTS {t}_hnsw ON {t} USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS {t}_doc ON {t} (doc_id);
"""


class PgVectorStore:
    def __init__(self, conn: Any, table: str = "kb_chunks", dim: int = 1024) -> None:
        if not table.replace("_", "").isalnum():
            raise ValueError("table name must be letters, digits and underscores")
        self.conn, self.table, self.dim = conn, table, dim
        register_vector(conn)

    def setup(self) -> None:
        with self.conn.transaction():
            self.conn.execute(DDL.format(t=self.table, dim=self.dim))

    def replace_docs(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        """Delete every chunk of these documents and insert the new ones, atomically:
        readers see the old version or the new one, never half of each."""
        doc_ids = sorted({c.doc_id for c in chunks})
        with self.conn.transaction():
            self.conn.execute(f"DELETE FROM {self.table} WHERE doc_id = ANY(%s)", [doc_ids])
            with self.conn.cursor() as cur:
                cur.executemany(
                    f"INSERT INTO {self.table} (id, doc_id, doc_title, section, text, audience,"
                    " effective, superseded_by, meta, embedding)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                    [
                        (
                            c.id,
                            c.doc_id,
                            c.doc_title,
                            c.section,
                            c.text,
                            c.meta["audience"],
                            c.meta["effective"],
                            c.meta.get("superseded_by"),
                            json.dumps(c.meta),
                            np.asarray(v, dtype=np.float32),
                        )
                        for c, v in zip(chunks, vectors, strict=True)
                    ],
                )

    def delete_docs(self, doc_ids: list[str]) -> None:
        with self.conn.transaction():
            self.conn.execute(f"DELETE FROM {self.table} WHERE doc_id = ANY(%s)", [doc_ids])

    def count(self) -> int:
        return self.conn.execute(f"SELECT count(*) FROM {self.table}").fetchone()[0]

    def search(self, query: np.ndarray, k: int, viewer: Viewer) -> list[Hit]:
        """Nearest chunks by cosine distance, with the access rules as SQL."""
        #             document in force), ordered by cosine distance (<=>), LIMIT k
        sql = f"""
            SELECT id, doc_id, doc_title, section, text, meta,
                   1 - (embedding <=> %(q)s) AS score
            FROM {self.table} c
            WHERE c.audience = ANY(%(audiences)s)
              AND c.effective <= %(as_of)s
              AND NOT EXISTS (SELECT 1 FROM {self.table} n
                              WHERE n.doc_id = c.superseded_by AND n.effective <= %(as_of)s)
            ORDER BY embedding <=> %(q)s
            LIMIT %(k)s
        """
        rows = self.conn.execute(
            sql,
            {
                "q": np.asarray(query, dtype=np.float32),
                "audiences": sorted(viewer.audiences),
                "as_of": viewer.as_of,
                "k": k,
            },
        ).fetchall()
        return [
            Hit(
                Chunk(id=r[0], doc_id=r[1], doc_title=r[2], section=r[3], text=r[4], meta=r[5]),
                float(r[6]),
            )
            for r in rows
        ]
