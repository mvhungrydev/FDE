"""Find which records are the same customer, then build one best record per customer."""

import polars as pl


class UnionFind:
    """Groups items that are linked, even indirectly: a-b and b-c puts a, b, c together."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        # TODO (Stage 4): an unseen item is its own parent. Follow parents up to the
        # root (an item that is its own parent) and return it. Bonus: path compression.
        raise NotImplementedError

    def union(self, a: str, b: str) -> None:
        raise NotImplementedError  # TODO (Stage 4): make one root point at the other


def assign_customers(records: pl.DataFrame) -> pl.DataFrame:
    """Add `customer_key`: records sharing an email, a phone or a legacy id get the same key.

    Each record links its own identifiers together, so a record with email E and
    phone P joins every other record that has E or P.
    """
    # TODO (Stage 4): for each record, union a node "record:<id>" with "email:<email>",
    # "phone:<phone>" and "legacy_id:<id>" for whichever are not null. Then number the
    # distinct roots 1, 2, 3... in order of first appearance, and add them as an Int64
    # column called customer_key.
    raise NotImplementedError


def merge(records: pl.DataFrame) -> pl.DataFrame:
    """One row per customer_key. For each field, take the newest non-null value."""
    # TODO (Stage 5): sort by updated_at (newest first, nulls last), group by
    # customer_key (keep order), and for each field take the first NON-NULL value:
    # legacy_id, name, email, phone, state, segment, signup_date, lifetime_value.
    # Also: sources = the sorted unique sources joined with "+", records = row count,
    # updated_at = the newest. Sort the result by customer_key.
    raise NotImplementedError
