import json

import pytest
from llmdesk.costs import Ledger

from docex.extract import build_request, extract, load_document
from tests.fakeapi import LABELS, FakeClaude, label_for, message, oracle

DOCS = LABELS.parent / "docs"


def run(fake, doc, kind):
    return extract(fake.client(), Ledger(), DOCS / doc, kind)


def test_text_documents_are_wrapped_and_kept_for_grounding():
    blocks, text = load_document(DOCS / "bol-01.txt")
    assert blocks[0]["text"].startswith('<document name="bol-01.txt">')
    assert "SF-240117" in text


def test_pdfs_go_as_document_blocks(tmp_path):
    pdf = tmp_path / "scan.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%fake but fine for a request shape\n%%EOF\n")
    blocks, text = load_document(pdf)
    assert blocks[0]["type"] == "document" and text is None
    assert blocks[0]["source"]["media_type"] == "application/pdf"


def test_request_shape():
    haiku = build_request("bol", [{"type": "text", "text": "x"}], "claude-haiku-5-5")
    assert haiku["output_config"]["format"]["type"] == "json_schema"
    assert haiku["output_config"]["format"]["schema"]["additionalProperties"] is False
    assert haiku["thinking"] == {"type": "disabled"} and "temperature" not in haiku
    sonnet = build_request("bol", [], "claude-sonnet-5-5")
    assert "thinking" not in sonnet  # Sonnet 5.5 refuses "disabled"


def test_clean_document_first_time():
    fake = FakeClaude(responder=oracle)
    result = run(fake, "bol-01.txt", "bol")
    assert result.status == "ok" and result.attempts == 1 and result.reasons == []
    assert result.value.total_weight_lb == 3840


def test_a_mistake_is_repaired_with_the_errors_quoted():
    good = label_for("bol-02")["expected"]
    fake = FakeClaude(message(json.dumps({**good, "total_pieces": 4})), responder=oracle)
    result = run(fake, "bol-02.txt", "bol")
    assert result.status == "ok" and result.attempts == 2
    repair = fake.requests[1]["messages"][-1]["content"]
    assert "pieces add up to 3, but total_pieces is 4" in repair


def test_a_broken_document_goes_to_review_without_escalating():
    fake = FakeClaude(responder=oracle)  # the oracle reports the document as written
    result = run(fake, "bol-06.txt", "bol")
    assert result.status == "review" and result.attempts == 2
    assert result.models == ["claude-haiku-5-5"]
    assert "document inconsistent" in result.reasons[0] and "1,770.0" in result.reasons[0]


def test_refusal_escalates_to_the_smart_model():
    fake = FakeClaude(message("", stop="refusal"), responder=oracle)
    result = run(fake, "claim-01.txt", "claim")
    assert result.status == "ok"
    assert result.models == ["claude-haiku-5-5", "claude-sonnet-5-5"]
    assert fake.requests[1]["model"] == "claude-sonnet-5-5"


def test_truncated_everywhere_fails_cleanly():
    cut = message('{"bol_number": "SF-2', stop="max_tokens")
    fake = FakeClaude(cut, cut)
    result = run(fake, "bol-01.txt", "bol")
    assert result.status == "failed" and result.value is None
    assert "stopped: max_tokens" in result.reasons[0]


def test_invented_values_are_sent_to_review():
    lie = {**label_for("claim-05")["expected"], "shipment_id": "SH-0009999"}
    fake = FakeClaude(message(json.dumps(lie)))
    result = run(fake, "claim-05.txt", "claim")
    assert result.status == "review"
    assert any("not found in the document: shipment_id=SH-0009999" in r for r in result.reasons)


@pytest.mark.parametrize(("doc", "kind"), [("claim-05.txt", "claim"), ("bol-04.txt", "bol")])
def test_business_rules_route_to_review(doc, kind):
    assert run(FakeClaude(responder=oracle), doc, kind).status == "review"
