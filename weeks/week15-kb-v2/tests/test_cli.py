import httpx2
from llmdesk.cassette import Cassette

from kb import cli
from tests.fakes import FakeClaude


def test_eval_retrieval(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "index_dir", lambda e: tmp_path / e.name)
    cli.main(["eval-retrieval", "--embedder", "hash"])
    out = capsys.readouterr().out
    assert "29 answerable questions" in out and "paraphrase" in out


def test_eval_answers_record_then_replay(capsys, tmp_path, monkeypatch):
    monkeypatch.setattr(cli, "index_dir", lambda e: tmp_path / e.name)
    monkeypatch.setenv("KB_LEDGER", str(tmp_path / "ledger.sqlite"))
    path = tmp_path / "answers.json"
    real_make_client = cli.make_client

    # Record: the cassette forwards to the fake Claude and saves every response.
    recorder = Cassette(path, mode="record", inner=FakeClaude().transport())
    monkeypatch.setattr(cli, "Cassette", lambda _path, mode: recorder)
    monkeypatch.setattr(
        cli,
        "make_client",
        lambda **kw: real_make_client(
            http_client=httpx2.Client(transport=recorder), base_url="http://fake.test"
        ),
    )
    cli.main(["eval-answers", "--embedder", "hash"])
    recorded = capsys.readouterr().out

    # Replay: no fake, no network; the cassette alone answers.
    monkeypatch.setattr(cli, "Cassette", lambda _path, mode: Cassette(path, mode="replay"))
    monkeypatch.setattr(cli, "make_client", real_make_client)
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://fake.test")
    cli.main(["eval-answers", "--embedder", "hash"])
    replayed = capsys.readouterr().out
    assert "abstained correctly   32/32" in recorded
    assert recorded.splitlines()[:5] == replayed.splitlines()[:5]
