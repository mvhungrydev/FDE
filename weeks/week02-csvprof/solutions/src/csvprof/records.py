"""Row-level validation: turn raw CSV rows into trusted, typed records."""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from csvprof.profile import is_null, parse_date

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")


class Customer(BaseModel):
    """One row of the customer export, after cleaning and checking."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore", frozen=True)

    customer_id: int = Field(gt=0)
    full_name: str = Field(min_length=1)
    email: str | None = None
    signup_date: date | None = None
    city: str | None = None
    lifetime_value: Decimal | None = Field(default=None, ge=0)

    @field_validator("email", "city", "lifetime_value", mode="before")
    @classmethod
    def nulls_become_none(cls, value: object) -> object:
        if isinstance(value, str) and is_null(value):
            return None
        return value

    @field_validator("signup_date", mode="before")
    @classmethod
    def parse_any_date_format(cls, value: object) -> object:
        if isinstance(value, str):
            if is_null(value):
                return None
            parsed = parse_date(value)
            if parsed is None:
                raise ValueError(f"not a recognised date: {value!r}")
            return parsed
        return value

    @field_validator("email")
    @classmethod
    def email_looks_real(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.lower()
        if not EMAIL_PATTERN.fullmatch(value):
            raise ValueError("not a valid email address")
        return value

    @field_validator("city")
    @classmethod
    def city_in_title_case(cls, value: str | None) -> str | None:
        return value.title() if value else value


@dataclass(frozen=True)
class RowError:
    """One reason one row was rejected."""

    row: int
    field: str
    message: str
    value: str


def validate_rows[T: BaseModel](
    rows: list[dict[str, str]], model: type[T]
) -> tuple[list[T], list[RowError]]:
    """Validate every row against a model. Returns (valid records, errors)."""
    valid: list[T] = []
    errors: list[RowError] = []
    for number, row in enumerate(rows, start=1):
        try:
            valid.append(model.model_validate(row))
        except ValidationError as exc:
            for error in exc.errors():
                field = ".".join(str(part) for part in error["loc"])
                errors.append(RowError(number, field, error["msg"], str(error.get("input", ""))))
    return valid, errors
