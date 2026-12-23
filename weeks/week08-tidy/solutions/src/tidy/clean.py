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
    return blank_to_null("email").str.to_lowercase().alias("email")


def clean_phone() -> pl.Expr:
    """Keep the digits; a leading US country code 1 is dropped; 10 digits -> '+1XXXXXXXXXX'.

    Anything that isn't 10 digits is left as its digits, so validation can reject it
    and the reject file shows what was actually there.
    """
    digits = pl.col("phone").str.replace_all(r"\D", "")
    ten = pl.when(digits.str.len_chars() == 11).then(digits.str.strip_prefix("1")).otherwise(digits)
    return (
        pl.when(digits == "")
        .then(None)
        .when(ten.str.len_chars() == 10)
        .then(pl.lit("+1") + ten)
        .otherwise(digits)
        .alias("phone")
    )


def clean_state() -> pl.Expr:
    upper = blank_to_null("state").str.to_uppercase()
    return upper.replace(STATE_NAMES).alias("state")


def clean_segment() -> pl.Expr:
    upper = blank_to_null("segment").str.to_uppercase()
    return upper.replace_strict(SEGMENTS, default=None, return_dtype=pl.String).alias("segment")


def clean_signup() -> pl.Expr:
    """Try each format in turn; the first that parses wins (pl.coalesce)."""
    text = blank_to_null("signup")
    return pl.coalesce(
        [text.str.strptime(pl.Date, fmt, strict=False) for fmt in DATE_FORMATS]
    ).alias("signup_date")


def clean_money() -> pl.Expr:
    """'$1,234.50' -> 1234.5. US formatting only: this export never uses decimal commas."""
    text = blank_to_null("lifetime_value").str.replace_all(r"[$,]", "")
    return text.cast(pl.Float64, strict=False).alias("lifetime_value")


def clean_updated() -> pl.Expr:
    return (
        pl.col("updated_at")
        .str.replace("T", " ")
        .str.slice(0, 16)
        .str.strptime(pl.Datetime, "%Y-%m-%d %H:%M", strict=False)
        .alias("updated_at")
    )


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
