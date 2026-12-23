"""Read each source into ONE common shape, with every column still raw text.

Mapping columns first and cleaning second means every cleaning rule is written
once, not once per source.
"""

from pathlib import Path

import polars as pl

COLUMNS = [
    "source",
    "legacy_id",
    "name",
    "email",
    "phone",
    "state",
    "segment",
    "signup",
    "lifetime_value",
    "updated_at",
]


def load_legacy(path: Path) -> pl.DataFrame:
    """The old CRM export: Windows-1252 text, semicolon-separated."""
    raw = pl.read_csv(
        path.read_bytes().decode("cp1252").encode(),
        separator=";",
        infer_schema=False,  # read everything as text; we decide the types
    )
    return raw.select(
        pl.lit("legacy").alias("source"),
        pl.col("CustID").alias("legacy_id"),
        pl.col("Name").alias("name"),
        pl.col("Email").alias("email"),
        pl.col("Phone").alias("phone"),
        pl.col("State").alias("state"),
        pl.col("Segment").alias("segment"),
        pl.col("Signup").alias("signup"),
        pl.col("LifetimeValue").alias("lifetime_value"),
        pl.col("LastUpdated").alias("updated_at"),
    )


def load_web(path: Path) -> pl.DataFrame:
    """Website sign-ups: JSON Lines, no CRM id and no lifetime value."""
    raw = pl.read_ndjson(path, infer_schema_length=None)
    return raw.select(
        pl.lit("web").alias("source"),
        pl.lit(None, dtype=pl.String).alias("legacy_id"),
        pl.col("name").cast(pl.String),
        pl.col("email").cast(pl.String),
        pl.col("phone").cast(pl.String),
        pl.col("state").cast(pl.String),
        pl.col("plan").cast(pl.String).alias("segment"),
        pl.col("signed_up").cast(pl.String).alias("signup"),
        pl.lit(None, dtype=pl.String).alias("lifetime_value"),
        pl.col("updated_at").cast(pl.String),
    )


def load_all(legacy: Path, web: Path) -> pl.DataFrame:
    return pl.concat([load_legacy(legacy), load_web(web)], how="vertical")
