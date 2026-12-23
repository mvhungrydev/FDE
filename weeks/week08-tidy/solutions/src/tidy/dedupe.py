"""Find which records are the same customer, then build one best record per customer."""

import polars as pl


class UnionFind:
    """Groups items that are linked, even indirectly: a-b and b-c puts a, b, c together."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self.parent.setdefault(item, item)
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:  # path compression: point everything at the root
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


def assign_customers(records: pl.DataFrame) -> pl.DataFrame:
    """Add `customer_key`: records sharing an email, a phone or a legacy id get the same key.

    Each record links its own identifiers together, so a record with email E and
    phone P joins every other record that has E or P.
    """
    uf = UnionFind()
    for row in records.select("record_id", "email", "phone", "legacy_id").iter_rows(named=True):
        node = f"record:{row['record_id']}"
        uf.find(node)
        for kind in ("email", "phone", "legacy_id"):
            if row[kind] is not None:
                uf.union(node, f"{kind}:{row[kind]}")
    roots = [uf.find(f"record:{rid}") for rid in records["record_id"]]
    keys = {root: n for n, root in enumerate(dict.fromkeys(roots), start=1)}
    return records.with_columns(pl.Series("customer_key", [keys[r] for r in roots], pl.Int64))


def merge(records: pl.DataFrame) -> pl.DataFrame:
    """One row per customer_key. For each field, take the newest non-null value."""
    fields = [
        "legacy_id",
        "name",
        "email",
        "phone",
        "state",
        "segment",
        "signup_date",
        "lifetime_value",
    ]
    return (
        records.sort("updated_at", descending=True, nulls_last=True)
        .group_by("customer_key", maintain_order=True)
        .agg(
            *[pl.col(f).drop_nulls().first().alias(f) for f in fields],
            pl.col("source").unique().sort().str.join("+").alias("sources"),
            pl.len().alias("records"),
            pl.col("updated_at").max().alias("updated_at"),
        )
        .sort("customer_key")
    )
