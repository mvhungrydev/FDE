"""Record-level rules, checked with Pandera. Failing records go to a reject file, with reasons."""

from datetime import date

import pandera.polars as pa
import polars as pl

VALID_STATES = ["TX", "OK", "CO", "AZ", "GA"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$"


def schema(as_of: date) -> pa.DataFrameSchema:
    return pa.DataFrameSchema(
        {
            "record_id": pa.Column(pl.UInt32, unique=True),
            "source": pa.Column(pl.String, pa.Check.isin(["legacy", "web"])),
            "legacy_id": pa.Column(pl.Int64, nullable=True),
            "name": pa.Column(pl.String, pa.Check.str_length(min_value=1)),
            "email": pa.Column(pl.String, pa.Check.str_matches(EMAIL), nullable=True),
            "phone": pa.Column(pl.String, pa.Check.str_matches(r"^\+1\d{10}$"), nullable=True),
            "state": pa.Column(pl.String, pa.Check.isin(VALID_STATES)),
            "segment": pa.Column(pl.String, pa.Check.isin(["retail", "smb", "enterprise"])),
            "signup_date": pa.Column(pl.Date, pa.Check.in_range(date(2015, 1, 1), as_of)),
            "lifetime_value": pa.Column(pl.Float64, pa.Check.ge(0), nullable=True),
            "updated_at": pa.Column(pl.Datetime, nullable=True),
        },
        checks=pa.Check(
            lambda data: data.lazyframe.select(
                pl.col("email").is_not_null() | pl.col("phone").is_not_null()
            ),
            error="needs an email or a phone to identify the customer",
        ),
        strict=True,
    )


def split_valid(df: pl.DataFrame, as_of: date) -> tuple[pl.DataFrame, pl.DataFrame]:
    """(valid records, rejects with a `reason` column). Never raises on bad data."""
    try:
        schema(as_of).validate(df, lazy=True)
        return df, df.clear().with_columns(pl.lit(None, dtype=pl.String).alias("reason"))
    except pa.errors.SchemaErrors as exc:
        failures = exc.failure_cases  # a Polars DataFrame: one row per failed check
        reasons = (
            failures.filter(pl.col("index").is_not_null())
            .with_columns(
                pl.concat_str(
                    [pl.col("column").fill_null("record"), pl.lit(": "), pl.col("check")]
                ).alias("reason")
            )
            .group_by("index")
            .agg(pl.col("reason").str.join("; "))
            .select(pl.col("index").cast(pl.UInt32).alias("row"), "reason")
        )
        indexed = df.with_row_index("row")
        rejects = indexed.join(reasons, on="row").drop("row").sort("record_id")
        valid = indexed.join(reasons, on="row", how="anti").drop("row")
        return valid, rejects
