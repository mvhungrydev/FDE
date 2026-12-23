"""Standardise every column. Each rule is a small Polars expression you can test on its own."""

import polars as pl

STATE_NAMES = {"TEXAS": "TX", "OKLAHOMA": "OK", "COLORADO": "CO", "ARIZONA": "AZ", "GEORGIA": "GA"}
SEGMENTS = {
    "RETAIL": "retail",
    "RTL": "retail",
    "SMB": "smb",
    "SMALL BUSINESS": "smb",
    "ENTERPRISE": "enterprise",
    "ENT": "enterprise",
    "ENT.": "enterprise",
}
DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%d-%b-%Y"]
NULLS = ["", "N/A", "NA", "NULL", "NONE", "-"]


def blank_to_null(col: str) -> pl.Expr:
    text = pl.col(col).str.strip_chars()
    return pl.when(text.str.to_uppercase().is_in(NULLS)).then(None).otherwise(text)


def clean_name() -> pl.Expr:
    """'  ana  RUIZ ' -> 'Ana Ruiz'."""
    return blank_to_null("name").str.replace_all(r"\s+", " ").str.to_titlecase().alias("name")


def clean_email() -> pl.Expr:
    # TODO (Stage 2)
    raise NotImplementedError


def clean_phone() -> pl.Expr:
    """Keep the digits; a leading US country code 1 is dropped; 10 digits -> '+1XXXXXXXXXX'.

    Anything that isn't 10 digits is left as its digits, so validation can reject it
    and the reject file shows what was actually there.
    """
    # TODO (Stage 2)
    raise NotImplementedError


def clean_state() -> pl.Expr:
    # TODO (Stage 2)
    raise NotImplementedError


def clean_segment() -> pl.Expr:
    # TODO (Stage 2)
    raise NotImplementedError


def clean_signup() -> pl.Expr:
    """Try each format in turn; the first that parses wins (pl.coalesce)."""
    # TODO (Stage 2)
    raise NotImplementedError


def clean_money() -> pl.Expr:
    """'$1,234.50' -> 1234.5. US formatting only: this export never uses decimal commas."""
    # TODO (Stage 2)
    raise NotImplementedError


def clean_updated() -> pl.Expr:
    # TODO (Stage 2)
    raise NotImplementedError


def standardise(raw: pl.DataFrame) -> pl.DataFrame:
    return raw.select(
        pl.col("source"),
        pl.col("legacy_id").cast(pl.Int64, strict=False),
        clean_name(),
        clean_email(),
        clean_phone(),
        clean_state(),
        clean_segment(),
        clean_signup(),
        clean_money(),
        clean_updated(),
    ).with_row_index("record_id")
