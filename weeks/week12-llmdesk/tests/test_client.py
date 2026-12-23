import pytest

from llmdesk.client import complete, stream
from llmdesk.costs import BudgetExceeded, Ledger
from tests.fakeapi import FakeClaude, message, text, thinking, usage

REQUEST = {
    "model": "claude-haiku-5-5",
    "max_tokens": 50,
    "messages": [{"role": "user", "content": "hi"}],
}


def test_complete_returns_text_and_records_cost():
    fake = FakeClaude(message([thinking(), text("Hello "), text("there")], use=usage(120, 8)))
    ledger = Ledger()
    reply = complete(fake.client(), ledger, purpose="t", **REQUEST)
    assert reply.text == "Hello there"  # text blocks only, chosen by type
    assert reply.cost == pytest.approx((120 * 0.10 + 8 * 0.50) / 1e6)
    assert ledger.summary()[0]["calls"] == 1


def test_budget_is_checked_before_the_call():
    fake = FakeClaude(message([text("never sent")]))
    with pytest.raises(BudgetExceeded):
        complete(fake.client(), Ledger(daily_budget=0.0), purpose="t", **REQUEST)
    assert fake.requests == []  # nothing went over the wire


def test_sdk_retries_overloaded_and_we_record_once():
    fake = FakeClaude(529, 529, message([text("ok")]))
    ledger = Ledger()
    reply = complete(fake.client(max_retries=3), ledger, purpose="t", **REQUEST)
    assert reply.text == "ok" and len(fake.requests) == 3
    assert ledger.summary()[0]["calls"] == 1


def test_stream_hands_over_text_as_it_arrives():
    fake = FakeClaude(
        message(
            [text("Demurrage is a fee for keeping a container too long.")],
            model="claude-sonnet-5-5",
            use=usage(30, 12),
        )
    )
    pieces: list[str] = []
    request = {**REQUEST, "model": "claude-sonnet-5-5"}
    reply = stream(fake.client(), Ledger(), purpose="ask", on_text=pieces.append, **request)
    assert len(pieces) > 5 and "".join(pieces) == reply.text
    assert reply.cost == pytest.approx((30 * 2 + 12 * 10) / 1e6)


def test_stopping_a_stream_early_still_records_its_cost():
    fake = FakeClaude(message([text("one two three four five six")], use=usage(30, 40)))
    ledger = Ledger()

    def stop_after_two(piece: str, seen: list[str] = []) -> None:  # noqa: B006
        seen.append(piece)
        if len(seen) == 2:
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        stream(fake.client(), ledger, purpose="ask", on_text=stop_after_two, **REQUEST)
    assert ledger.summary()[0]["calls"] == 1
