"""Validation and deduplication, on small hand-made records."""

from datetime import date, datetime

import polars as pl

from tidy.dedupe import UnionFind, assign_customers, merge
from tidy.validate import split_valid

AS_OF = date(2026, 6, 30)


def record(rid, **overrides):
    base = {
        "record_id": rid,
        "source": "legacy",
        "legacy_id": None,
        "name": "Ana Ruiz",
        "email": "ana@example.com",
        "phone": "+12145550101",
        "state": "TX",
        "segment": "retail",
        "signup_date": date(2024, 1, 1),
        "lifetime_value": 10.0,
        "updated_at": datetime(2025, 1, 1),
    }
    return {**base, **overrides}


SCHEMA = {
    "record_id": pl.UInt32,
    "source": pl.String,
    "legacy_id": pl.Int64,
    "name": pl.String,
    "email": pl.String,
    "phone": pl.String,
    "state": pl.String,
    "segment": pl.String,
    "signup_date": pl.Date,
    "lifetime_value": pl.Float64,
    "updated_at": pl.Datetime,
}


def frame(*records):
    return pl.DataFrame(list(records), schema=SCHEMA)


def test_valid_records_pass():
    valid, rejects = split_valid(frame(record(0), record(1, email=None)), AS_OF)
    assert valid.height == 2 and rejects.height == 0


def test_each_bad_value_is_rejected_with_a_reason():
    df = frame(
        record(0),
        record(1, email="broken@"),
        record(2, phone="5550101"),
        record(3, state="ZZ"),
        record(4, signup_date=date(2031, 1, 1)),
        record(5, email=None, phone=None),
        record(6, segment=None),
    )
    valid, rejects = split_valid(df, AS_OF)
    assert valid["record_id"].to_list() == [0]
    reasons = dict(zip(rejects["record_id"].to_list(), rejects["reason"].to_list(), strict=True))
    assert "email" in reasons[1]
    assert "phone" in reasons[2]
    assert "state" in reasons[3]
    assert "signup_date" in reasons[4]
    assert "email or a phone" in reasons[5]
    assert "segment" in reasons[6]


def test_union_find_links_indirectly():
    uf = UnionFind()
    uf.union("a", "b")
    uf.union("b", "c")
    uf.find("d")
    assert uf.find("a") == uf.find("c") != uf.find("d")


def test_records_linked_by_email_or_phone_become_one_customer():
    df = frame(
        record(0, email="ana@example.com", phone="+12145550101"),
        record(1, email=None, phone="+12145550101"),  # same phone
        record(2, email="ana@example.com", phone=None),  # same email
        record(3, email="ben@example.com", phone="+19725550000"),
    )
    keys = assign_customers(df)["customer_key"].to_list()
    assert keys[0] == keys[1] == keys[2] != keys[3]


def test_merge_takes_the_newest_non_null_value():
    df = assign_customers(
        frame(
            record(
                0,
                source="legacy",
                legacy_id=100007,
                state="TX",
                lifetime_value=50.0,
                updated_at=datetime(2025, 1, 1),
            ),
            record(
                1,
                source="web",
                legacy_id=None,
                state="OK",
                lifetime_value=None,
                updated_at=datetime(2026, 1, 1),
            ),
        )
    )
    [customer] = merge(df).to_dicts()
    assert customer["state"] == "OK"  # newest record wins
    assert customer["lifetime_value"] == 50.0  # but nulls fall back to older records
    assert customer["legacy_id"] == 100007
    assert customer["sources"] == "legacy+web"
    assert customer["records"] == 2
