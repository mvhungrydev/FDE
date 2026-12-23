import pytest

from llmdesk.costs import BudgetExceeded, Ledger, UnknownModel, cost, price_for, worst_case
from tests.fakeapi import usage


def test_plain_call():
    # 1,000 in at $2/M + 200 out at $10/M = 0.002 + 0.002
    assert cost("claude-sonnet-5-5", usage(1000, 200)) == pytest.approx(0.004)


def test_cache_writes_and_reads_are_priced_separately():
    # Sonnet: 100 uncached ($2), 2,000 written ($2.50), 0 read, 50 out ($10)
    first = cost("claude-sonnet-5-5", usage(100, 50, cache_write=2000))
    assert first == pytest.approx((100 * 2 + 2000 * 2.5 + 50 * 10) / 1e6)
    # next call reads the same 2,000 tokens at $0.10
    second = cost("claude-sonnet-5-5", usage(100, 50, cache_read=2000))
    assert second == pytest.approx((100 * 2 + 2000 * 0.10 + 50 * 10) / 1e6)
    assert second < first / 4


def test_one_hour_cache_writes_cost_more():
    use = {
        **usage(0, 0, cache_write=1000),
        "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 1000},
    }
    assert cost("claude-sonnet-5-5", use) == pytest.approx(1000 * 4.00 / 1e6)


def test_haiku_price_tier_depends_on_the_whole_prompt():
    small = cost("claude-haiku-5-5", usage(90_000, 1000, cache_read=10_000))
    big = cost("claude-haiku-5-5", usage(90_000, 1000, cache_read=20_000))
    assert small == pytest.approx((90_000 * 0.10 + 10_000 * 0.01 + 1000 * 0.50) / 1e6)
    assert big == pytest.approx((90_000 * 0.50 + 20_000 * 0.05 + 1000 * 2.50) / 1e6)


def test_sdk_usage_objects_work_too():
    from anthropic.types import Usage

    sdk = Usage(
        input_tokens=1000,
        output_tokens=200,
        cache_creation_input_tokens=None,
        cache_read_input_tokens=None,
    )
    assert cost("claude-sonnet-5-5", sdk) == pytest.approx(0.004)


def test_unknown_models_are_refused():
    with pytest.raises(UnknownModel):
        price_for("claude-imaginary-9", 10)


def test_worst_case():
    assert worst_case("claude-haiku-5-5", 1000, 50) == pytest.approx((100 + 25) / 1e6)


def test_ledger_refuses_to_overspend():
    ledger = Ledger(daily_budget=0.01)
    ledger.record("claude-sonnet-5-5", usage(2000, 500), "test", 1.0)  # $0.009
    ledger.check(0.0009)
    with pytest.raises(BudgetExceeded, match="already spent"):
        ledger.check(0.002)


def test_ledger_summary_groups_calls():
    ledger = Ledger()
    for _ in range(3):
        ledger.record("claude-haiku-5-5", usage(100, 10), "classify", 0.5)
    ledger.record("claude-sonnet-5-5", usage(1000, 100), "draft", 2.0)
    rows = {r["purpose"]: r for r in ledger.summary()}
    assert rows["classify"]["calls"] == 3 and rows["classify"]["input"] == 300
    assert rows["draft"]["avg_seconds"] == 2.0
