import pytest

from shipagent.budget import Budget, BudgetExceeded
from shipagent.memory import STUB, notes_section, trim_tool_results


def check(budget, **kw):
    args = {"model_calls": 0, "spent": 0.0, "next_call_worst_case": 0.0, "tool_counts": {}}
    budget.check(**(args | kw))


def test_each_limit_names_itself():
    t = [0.0]
    b = Budget(
        max_model_calls=5, max_cost=0.10, max_seconds=30, max_calls_per_tool=4, clock=lambda: t[0]
    )
    check(b, model_calls=4, spent=0.05, next_call_worst_case=0.04, tool_counts={"x": 4})
    cases = [
        ({"model_calls": 5}, "max_model_calls"),
        ({"spent": 0.07, "next_call_worst_case": 0.04}, "max_cost"),
        ({"tool_counts": {"get_shipment": 5}}, "max_calls_per_tool"),
    ]
    for kw, limit in cases:
        with pytest.raises(BudgetExceeded) as err:
            check(b, **kw)
        assert err.value.limit == limit
    t[0] = 31
    with pytest.raises(BudgetExceeded, match="max_seconds"):
        check(b)


def test_money_is_checked_before_spending_it():
    b = Budget(max_cost=0.10)
    with pytest.raises(BudgetExceeded, match=r"next call could add \$0\.0600"):
        check(b, spent=0.05, next_call_worst_case=0.06)  # 0.05 spent is under the limit


def result(text, error=False):
    block = {"type": "tool_result", "tool_use_id": "t", "content": text}
    return block | ({"is_error": True} if error else {})


def conversation(*texts_and_errors):
    messages = [{"role": "user", "content": "goal"}]
    for text, error in texts_and_errors:
        messages += [
            {"role": "assistant", "content": [{"type": "text", "text": "..."}]},
            {"role": "user", "content": [result(text, error)]},
        ]
    return messages


def contents(messages):
    return [b["content"] for m in messages[1:] if m["role"] == "user" for b in m["content"]]


def test_trim_keeps_newest_errors_and_short_results():
    long = "x" * 1000
    messages = conversation(
        (long, False), ("short", False), (long, True), (long, False), (long, False), (long, False)
    )
    removed = trim_tool_results(messages, keep_last=3)
    got = contents(messages)
    assert got[0] == STUB.format(n=1000)  # old, long, ok -> trimmed
    assert got[1] == "short"  # too short to bother
    assert got[2] == long  # an error: kept
    assert got[3:] == [long, long, long]  # the newest three
    assert removed == 1000 - len(STUB.format(n=1000))
    assert trim_tool_results(messages, keep_last=3) == 0  # running it again changes nothing


def test_notes_section():
    assert notes_section([]) == ""
    text = notes_section([f"n{i}" for i in range(30)], limit=20)
    assert "- n29" in text and "- n9\n" not in text and "- n10" in text
