import pytest

from kb.ingest import chunk_docs, chunk_section, load_docs, parse_doc, split_sections
from tests.fakes import REPO

KB = REPO / "kb"


def test_front_matter(tmp_path):
    doc = parse_doc(KB / "policies" / "claims-2025.md")
    assert doc.id == "claims-2025" and doc.meta["superseded_by"] == "claims-2026"
    bad = tmp_path / "x.md"
    bad.write_text("# no front matter\n")
    with pytest.raises(ValueError, match="front matter"):
        parse_doc(bad)


def test_duplicate_ids_are_refused(tmp_path):
    for name in ("a.md", "b.md"):
        (tmp_path / name).write_text(
            "---\nid: same\ntitle: T\naudience: public\neffective: 2026-01-01\n---\nbody\n"
        )
    with pytest.raises(ValueError, match="duplicate"):
        load_docs(tmp_path)


def test_sections():
    body = "# Title\nintro line\n\n## First\none\n\n## Second\ntwo\n"
    assert split_sections(body) == [("Overview", "intro line"), ("First", "one"), ("Second", "two")]


def test_paragraphs_are_packed_not_split():
    text = "\n\n".join(["word " * 40] * 3)  # three 40-word paragraphs
    chunks = chunk_section(text, max_words=100, overlap=10)
    assert [len(c.split()) for c in chunks] == [80, 40]


def test_a_long_paragraph_is_windowed_with_overlap():
    words = [f"w{i}" for i in range(250)]
    chunks = chunk_section(" ".join(words), max_words=100, overlap=20)
    assert [c.split()[0] for c in chunks] == ["w0", "w80", "w160"]
    assert chunks[-1].split()[-1] == "w249"
    assert chunks[0].split()[-20:] == chunks[1].split()[:20]


def test_corpus_chunks():
    chunks = chunk_docs(load_docs(KB))
    ids = [c.id for c in chunks]
    assert len(ids) == len(set(ids)) == 59
    table = next(c for c in chunks if c.id == "late-delivery#automatic-credits")
    assert "| 3 to 5    | 10%" in table.text  # the table stayed whole
    assert table.embed_text.startswith("Late delivery credits > Automatic credits")
    internal = next(c for c in chunks if c.doc_id == "lone-star-freight")
    assert internal.meta["audience"] == "internal"
