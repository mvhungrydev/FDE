"""Tests for csvprof.numbers, written in Week 3."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from csvprof.numbers import parse_number

# --- Example-based tests: one row per rule in the docstring -------------------


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("1250", "1250"),
        ("1250.5", "1250.5"),
        ("1,250.50", "1250.50"),
        ("1.250,50", "1250.50"),
        ("$1,250.50", "1250.50"),
        ("€1.250,50", "1250.50"),
        ("£12", "12"),
        ("-45", "-45"),
        ("(45.00)", "-45.00"),
        ("($1,250.00)", "-1250.00"),
        ("  12  ", "12"),
        ("1,250", "1250"),  # one comma + three digits = thousands
        ("12,5", "12.5"),  # one comma + other digit count = decimal comma
        ("1,250,000", "1250000"),
        ("1.250.000", "1250000"),
        ("0.75", "0.75"),
    ],
)
def test_parses(text, expected):
    assert parse_number(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["", "NA", "n/a", "-", "  "])
def test_nulls_are_none(text):
    assert parse_number(text) is None


@pytest.mark.parametrize("text", ["abc", "12abc", "1.2.3,4,5x", "$", "()", "1 250"])
def test_garbage_raises(text):
    with pytest.raises(ValueError):
        parse_number(text)


# --- Property-based tests: Hypothesis invents the inputs ----------------------

money = st.decimals(min_value=0, max_value=10_000_000, places=2, allow_nan=False)


def us_style(value: Decimal) -> str:
    return f"{value:,.2f}"  # 1234567.5 -> "1,234,567.50"


def eu_style(value: Decimal) -> str:
    return us_style(value).replace(",", "_").replace(".", ",").replace("_", ".")


@given(money)
def test_us_round_trip(value):
    assert parse_number(us_style(value)) == value


@given(money)
def test_eu_round_trip(value):
    assert parse_number(eu_style(value)) == value


@given(money)
def test_brackets_mean_negative(value):
    assert parse_number(f"({us_style(value)})") == -value


@given(st.integers(min_value=1000, max_value=10_000_000))
def test_whole_numbers_with_thousands_commas(value):
    assert parse_number(f"{value:,}") == value
