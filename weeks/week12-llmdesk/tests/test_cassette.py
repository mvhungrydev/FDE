import json

import anthropic
import httpx2
import pytest

from llmdesk.cassette import Cassette, CassetteMiss
from llmdesk.cli import main
from llmdesk.client import make_client
from llmdesk.costs import Ledger
from llmdesk.evals import load_cases, run_eval
from llmdesk.triage import DATA, classify
from tests.fakeapi import FakeClaude, keyword_classifier


def client_for(cassette):
    return make_client(
        http_client=httpx2.Client(transport=cassette), base_url="http://fake.test", max_retries=0
    )


def test_record_then_replay_without_the_api(tmp_path):
    path = tmp_path / "c.json"
    fake = FakeClaude(responder=keyword_classifier)
    recorder = Cassette(path, mode="record", inner=fake.transport())
    first = classify(client_for(recorder), Ledger(), "Invoice INV-1 is wrong")
    player = Cassette(path, mode="replay")  # no inner transport at all
    second = classify(client_for(player), Ledger(), "Invoice INV-1 is wrong")
    assert (first.topic, first.priority) == (second.topic, second.priority) == ("billing", "normal")
    assert len(fake.requests) == 1 and player.hits == 1


def test_a_changed_request_is_a_miss(tmp_path):
    path = tmp_path / "c.json"
    recorder = Cassette(
        path, mode="record", inner=FakeClaude(responder=keyword_classifier).transport()
    )
    classify(client_for(recorder), Ledger(), "Need a pickup", prompt="v2")
    # The SDK wraps anything a transport raises in APIConnectionError; the cause says why.
    with pytest.raises(anthropic.APIConnectionError) as caught:
        classify(client_for(Cassette(path)), Ledger(), "Need a pickup", prompt="v1")
    assert isinstance(caught.value.__cause__, CassetteMiss)


def test_no_secrets_and_no_failures_are_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-SECRET")
    path = tmp_path / "c.json"
    fake = FakeClaude(400, responder=None)
    recorder = Cassette(path, mode="record", inner=fake.transport())
    with pytest.raises(Exception):  # noqa: B017 - the SDK raises BadRequestError
        classify(client_for(recorder), Ledger(), "hello")
    assert not path.exists()
    fake = FakeClaude(responder=keyword_classifier)
    classify(client_for(Cassette(path, "record", fake.transport())), Ledger(), "hello")
    assert "SECRET" not in path.read_text()


def test_eval_command_replays_offline(tmp_path, monkeypatch, capsys):
    path = tmp_path / "eval.json"
    recorder = Cassette(
        path, mode="record", inner=FakeClaude(responder=keyword_classifier).transport()
    )
    cases = load_cases(DATA / "golden.jsonl")
    expected = run_eval(cases, lambda t: classify(client_for(recorder), Ledger(), t))
    monkeypatch.setenv("LLMDESK_LEDGER", str(tmp_path / "ledger.sqlite"))
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "http://fake.test")
    main(["eval", "--prompt", "v2", "--cassette", str(path)])
    out = capsys.readouterr().out
    assert f"topic accuracy     {expected.topic_accuracy:6.1%}" in out
    assert "36 replayed" in out
    assert len(json.loads(path.read_text())) == 36
