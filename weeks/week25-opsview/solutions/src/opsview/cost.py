"""What each model call cost, from the usage the API reports.

Prices per million tokens (USD), from Anthropic's pricing page (checked December 2026).
Re-check them before you show a customer a cost dashboard: prices change. Cache writes
are left out to keep this short; add them if you use prompt caching heavily.
"""

from __future__ import annotations

PRICES = {  # model: (input, output, cache read) per million tokens
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
}
HAIKU_LONG = (0.50, 2.50, 0.05)  # Haiku 5.5, prompts over 100k tokens
LONG_CONTEXT = 100_000


def model_key(model: str) -> str:
    """Bedrock ids ('us.anthropic.claude-haiku-5-5') and API ids map to one price row."""
    return model.rsplit("anthropic.", 1)[-1]


def call_cost(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0) -> float:
    """Dollars for one call. input_tokens excludes cache reads, as the API reports it."""
    key = model_key(model)
    if key not in PRICES:
        raise KeyError(f"no price for {model!r}")
    prices = PRICES[key]
    if key == "claude-haiku-5-5" and input_tokens + cache_read > LONG_CONTEXT:
        prices = HAIKU_LONG
    inp, out, cached = prices
    return (input_tokens * inp + output_tokens * out + cache_read * cached) / 1_000_000
