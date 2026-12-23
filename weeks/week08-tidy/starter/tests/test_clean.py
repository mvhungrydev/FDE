"""Each cleaning rule, tested on a tiny frame."""

from datetime import date, datetime

import polars as pl
import pytest

from tidy.clean import (
    clean_email,
    clean_money,
    clean_name,
    clean_phone,
    clean_segment,
    clean_signup,
    clean_state,
    clean_updated,
)


def apply(expr, column, values):
    return (
        pl.DataFrame({column: values}, schema={column: pl.String})
        .select(expr)
        .to_series()
        .to_list()
    )


def test_names():
    assert apply(clean_name(), "name", ["  ana  RUIZ ", "JOSÉ EVANS", "", None]) == [
        "Ana Ruiz",
        "José Evans",
        None,
        None,
    ]


def test_emails():
    assert apply(clean_email(), "email", [" Ana.Ruiz@Example.COM ", "N/A", ""]) == [
        "ana.ruiz@example.com",
        None,
        None,
    ]


@pytest.mark.parametrize(
    "raw", ["(214) 555-0101", "214.555.0101", "+1 214 555 0101", "2145550101", "1-214-555-0101"]
)
def test_phone_formats_agree(raw):
    assert apply(clean_phone(), "phone", [raw]) == ["+12145550101"]


def test_bad_phones_keep_their_digits_for_the_reject_file():
    assert apply(clean_phone(), "phone", ["555-0101", "", None]) == ["5550101", None, None]


def test_states():
    assert apply(clean_state(), "state", ["TX", "texas", " ok ", "Georgia", "ZZ"]) == [
        "TX",
        "TX",
        "OK",
        "GA",
        "ZZ",
    ]


def test_segments():
    values = ["retail", " RTL", "Small Business", "smb", "Ent.", "ENTERPRISE", "gold"]
    assert apply(clean_segment(), "segment", values) == [
        "retail",
        "retail",
        "smb",
        "smb",
        "enterprise",
        "enterprise",
        None,
    ]


def test_dates_in_three_formats():
    assert apply(clean_signup(), "signup", ["2025-03-14", "03/14/2025", "14-Mar-2025", "soon"]) == [
        date(2025, 3, 14),
        date(2025, 3, 14),
        date(2025, 3, 14),
        None,
    ]


def test_money():
    assert apply(clean_money(), "lifetime_value", ["$1,234.50", "99.5", "N/A", "", "lots"]) == [
        1234.5,
        99.5,
        None,
        None,
        None,
    ]


def test_updated_at_from_both_sources():
    assert apply(clean_updated(), "updated_at", ["2025-09-22 07:18", "2025-09-02T22:51:00"]) == [
        datetime(2025, 9, 22, 7, 18),
        datetime(2025, 9, 2, 22, 51),
    ]
