"""Markdown documents in, chunks out.

A chunk is the unit you retrieve and cite. Too big, and the right sentence is buried in
noise (and every answer costs more); too small, and a rule loses the context that makes
it make sense. We split by section first (authors already grouped related sentences),
then pack paragraphs up to a size limit, and give every chunk a header naming its
document and section, so "9 calendar days" never floats free of "claims".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import yaml

MAX_WORDS = 150
OVERLAP_WORDS = 30


@dataclass(frozen=True)
class Doc:
    id: str
    title: str
    audience: str
    effective: date
    body: str
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Chunk:
    id: str  # stable: "claims-2026#deadlines" (plus "-2" etc. when a section splits)
    doc_id: str
    doc_title: str
    section: str
    text: str
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def header(self) -> str:
        return f"{self.doc_title} > {self.section}"

    @property
    def embed_text(self) -> str:
        """What we embed: the header gives every chunk its context."""
        return f"{self.header}\n\n{self.text}"


def parse_doc(path: Path) -> Doc:
    raw = path.read_text(encoding="utf-8")
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.DOTALL)
    if not match:
        raise ValueError(f"{path.name}: missing front matter")
    meta = yaml.safe_load(match.group(1))
    for key in ("id", "title", "audience", "effective"):
        if key not in meta:
            raise ValueError(f"{path.name}: front matter needs {key!r}")
    return Doc(
        id=meta["id"],
        title=meta["title"],
        audience=meta["audience"],
        effective=meta["effective"],
        body=match.group(2),
        meta=meta,
    )


def load_docs(folder: str | Path) -> list[Doc]:
    docs = [parse_doc(p) for p in sorted(Path(folder).rglob("*.md"))]
    ids = [d.id for d in docs]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"duplicate document ids: {sorted(duplicates)}")
    return docs


def split_sections(body: str) -> list[tuple[str, str]]:
    """'## Heading' starts a section. Text before the first one becomes 'Overview'."""
    sections: list[tuple[str, str]] = []
    heading, lines = "Overview", []
    for line in body.splitlines():
        if line.startswith("# "):  # the document title: already in the header
            continue
        if line.startswith("## "):
            if "".join(lines).strip():
                sections.append((heading, "\n".join(lines).strip()))
            heading, lines = line[3:].strip(), []
        else:
            lines.append(line)
    if "".join(lines).strip():
        sections.append((heading, "\n".join(lines).strip()))
    return sections


def paragraphs(text: str) -> list[str]:
    """Blank lines separate paragraphs. A table or list stays in one piece."""
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def chunk_section(text: str, max_words: int = MAX_WORDS, overlap: int = OVERLAP_WORDS) -> list[str]:
    """Pack whole paragraphs into chunks of at most max_words. A single paragraph
    longer than that is cut into windows of max_words that overlap by `overlap`."""
    chunks: list[str] = []
    current: list[str] = []
    size = 0
    for para in paragraphs(text):
        words = para.split()
        if len(words) > max_words:
            if current:
                chunks.append("\n\n".join(current))
                current, size = [], 0
            step = max_words - overlap
            for start in range(0, len(words), step):
                chunks.append(" ".join(words[start : start + max_words]))
                if start + max_words >= len(words):
                    break
            continue
        if size + len(words) > max_words and current:
            chunks.append("\n\n".join(current))
            current, size = [], 0
        current.append(para)
        size += len(words)
    if current:
        chunks.append("\n\n".join(current))
    return chunks


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def chunk_docs(
    docs: list[Doc], max_words: int = MAX_WORDS, overlap: int = OVERLAP_WORDS
) -> list[Chunk]:
    chunks = []
    for doc in docs:
        meta = {
            "audience": doc.audience,
            "effective": doc.effective.isoformat(),
            **{k: doc.meta[k] for k in ("supersedes", "superseded_by") if k in doc.meta},
        }
        for section, text in split_sections(doc.body):
            pieces = chunk_section(text, max_words, overlap)
            for n, piece in enumerate(pieces, start=1):
                suffix = "" if len(pieces) == 1 else f"-{n}"
                chunks.append(
                    Chunk(
                        id=f"{doc.id}#{slug(section)}{suffix}",
                        doc_id=doc.id,
                        doc_title=doc.title,
                        section=section,
                        text=piece,
                        meta=meta,
                    )
                )
    return chunks
