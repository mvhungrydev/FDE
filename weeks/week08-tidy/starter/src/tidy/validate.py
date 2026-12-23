"""Record-level rules, checked with Pandera. Failing records go to a reject file, with reasons."""

from datetime import date

import pandera.polars as pa
import polars as pl

VALID_STATES = ["TX", "OK", "CO", "AZ", "GA"]
EMAIL = r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$"


def schema(as_of: date) -> pa.DataFrameSchema:
    # TODO (Stage 3): a pa.DataFrameSchema, strict=True, with one pa.Column per field:
    #   record_id UInt32 unique; source in {legacy, web}; legacy_id Int64 nullable;
    #   name at least 1 character; email matching EMAIL (nullable); phone matching
    #   r"^\+1\d{10}$" (nullable); state in VALID_STATES; segment in {retail, smb,
    #   enterprise}; signup_date between 2015-01-01 and as_of; lifetime_value >= 0
    #   (nullable); updated_at Datetime (nullable).
    # Plus ONE dataframe-level check: every row needs an email or a phone, with
    # error="needs an email or a phone to identify the customer".
    raise NotImplementedError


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
