"""Row-level validation: turn raw CSV rows into trusted, typed records."""

import re
from dataclasses import dataclass
from datetime import date  # noqa: F401
from decimal import Decimal  # noqa: F401

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator  # noqa: F401

from csvprof.profile import is_null, parse_date  # noqa: F401

EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}")


class Customer(BaseModel):
    """One row of the customer export, after cleaning and checking.

    TODO (Stage 5):
      model_config: strip whitespace from every string, ignore extra columns,
                    frozen
      customer_id: int, greater than 0
      full_name: str, at least 1 character (after stripping)
      email: str | None = None      lower-cased; must fully match EMAIL_PATTERN
                                    or fail with "not a valid email address"
      signup_date: date | None = None   accept any format parse_date knows;
                                        fail with "not a recognised date: ..."
      city: str | None = None       stored in Title Case
      lifetime_value: Decimal | None = None, not negative

      Null tokens ("", "NA", "-", ...) become None for every optional field.
      You need mode="before" validators for anything that must run before
      Pydantic tries to convert the type.
    """


@dataclass(frozen=True)
class RowError:
    """One reason one row was rejected.

    TODO (Stage 5): fields row: int, field: str, message: str, value: str
    """


def validate_rows[T: BaseModel](
    rows: list[dict[str, str]], model: type[T]
) -> tuple[list[T], list[RowError]]:
    """Validate every row against a model. Returns (valid records, errors).

    TODO (Stage 5): number rows from 1. For each row, try
    model.model_validate(row). On ValidationError, add one RowError per entry
    in exc.errors(): field is the entry's "loc" joined with ".", message is
    its "msg", value is str() of its "input".
    """
    raise NotImplementedError
