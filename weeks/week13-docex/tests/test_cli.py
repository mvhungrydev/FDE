import httpx2
from llmdesk.cassette import Cassette
from llmdesk.client import make_client
from llmdesk.costs import Ledger

from docex.cli import main
from docex.evals import load_labels, score
from docex.extract import extract
from tests.fakeapi import LABELS, FakeClaude, oracle

DOCS = LABELS.parent / "docs"


def test_eval_replays_offline(tmp_path, monkeypatch, capsys):
    path = tmp_path / "eval.json"
    recorder = Cassette(path, mode="record", inner=FakeClaude(responder=oracle).transport())
    client = make_client(http_client=httpx2.Client(transport=recorder), base_url="http://fake.test")
    score(
        load_labels(LABELS), lambda lab: extract(client, Ledger(), DOCS / lab["doc"], lab["kind"])
    )
    monkeypatch.setenv("DOCEX_LEDGER", str(tmp_path / "ledger.sqlite"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://fake.test")
    main(["eval", "--cassette", str(path)])
    out = capsys.readouterr().out
    assert "field accuracy   100.0%" in out and "right outcome    14/14" in out
