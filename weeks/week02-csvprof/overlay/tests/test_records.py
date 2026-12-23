"""Tests for csvprof.records. Run with: uv run pytest tests/test_records.py"""

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from csvprof.records import Customer, RowError, validate_rows

GOOD = {
    "customer_id": "1001",
    "full_name": "  Ana Ruiz ",
    "email": "Ana.Ruiz@Example.com",
    "signup_date": "03/14/2025",
    "city": "dallas",
    "lifetime_value": "1520.50",
}


def with_(**changes):
    return {**GOOD, **changes}


# --- Stage 5: the Customer model -----------------------------------------------


def test_good_row_is_cleaned_and_typed():
    customer = Customer.model_validate(GOOD)
    assert customer.customer_id == 1001
    assert customer.full_name == "Ana Ruiz"
    assert customer.email == "ana.ruiz@example.com"
    assert customer.signup_date == date(2025, 3, 14)
    assert customer.city == "Dallas"
    assert customer.lifetime_value == Decimal("1520.50")


@pytest.mark.parametrize("field", ["email", "signup_date", "city", "lifetime_value"])
@pytest.mark.parametrize("null", ["", "NA", "n/a", "NULL", "-"])
def test_null_tokens_become_none(field, null):
    assert getattr(Customer.model_validate(with_(**{field: null})), field) is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("customer_id", "abc"),
        ("customer_id", "0"),
        ("full_name", "   "),
        ("email", "ben.carter@example"),
        ("email", "not an email"),
        ("signup_date", "TBD"),
        ("signup_date", "2025-02-30"),
        ("lifetime_value", "-5"),
        ("lifetime_value", "lots"),
    ],
)
def test_bad_values_are_rejected(field, value):
    with pytest.raises(ValidationError) as caught:
        Customer.model_validate(with_(**{field: value}))
    assert caught.value.errors()[0]["loc"] == (field,)


def test_missing_required_field_is_rejected():
    row = dict(GOOD)
    del row["full_name"]
    with pytest.raises(ValidationError):
        Customer.model_validate(row)


def test_extra_columns_are_ignored():
    customer = Customer.model_validate(with_(notes="vip"))
    assert not hasattr(customer, "notes")


# --- Stage 5: validate_rows ------------------------------------------------------


def test_validate_rows_splits_good_and_bad():
    rows = [GOOD, with_(email="nope"), with_(customer_id="1002")]
    valid, errors = validate_rows(rows, Customer)
    assert [c.customer_id for c in valid] == [1001, 1002]
    assert errors == [
        RowError(row=2, field="email", message=errors[0].message, value="nope"),
    ]
    assert "valid email" in errors[0].message


def test_validate_rows_reports_every_error_in_a_row():
    _, errors = validate_rows([with_(email="nope", signup_date="soon")], Customer)
    assert sorted(e.field for e in errors) == ["email", "signup_date"]
    assert {e.row for e in errors} == {1}
