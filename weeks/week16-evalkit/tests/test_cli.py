import httpx2
from llmdesk.cassette import Cassette
from llmdesk.client import make_client

from evalkit import cli
from tests.fakes import FakeClaude, oracle_judge


def test_checks_and_compare(capsys):
    cli.main(["checks"])
    cli.main(["compare"])
    out = capsys.readouterr().out
    assert "system B: 30/32" in out and "not shown to be different" in out


def test_judge_record_replay_then_gate(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "RESULTS", tmp_path / "results")
    monkeypatch.setenv("EVALKIT_LEDGER", str(tmp_path / "ledger.sqlite"))
    path = tmp_path / "judge.json"
    recorder = Cassette(path, mode="record", inner=FakeClaude(oracle_judge).transport())
    monkeypatch.setattr(
        cli,
        "client_for",
        lambda name, record: make_client(
            http_client=httpx2.Client(transport=recorder), base_url="http://fake.test"
        ),
    )
    cli.main(["judge", "--system", "B"])
    recorded = capsys.readouterr().out
    assert "Cohen's kappa 1.00" in recorded
    monkeypatch.setattr(
        cli,
        "client_for",
        lambda name, record: make_client(
            http_client=httpx2.Client(transport=Cassette(path, mode="replay")),
            base_url="http://fake.test",
            max_retries=0,
        ),
    )
    cli.main(["judge", "--system", "B"])
    assert capsys.readouterr().out.splitlines()[:3] == recorded.splitlines()[:3]
    cli.main(["gate", "--system", "B"])
    assert "gate passed" in capsys.readouterr().out
