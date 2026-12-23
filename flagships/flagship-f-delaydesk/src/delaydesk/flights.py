"""Flights in the shape of BTS on-time performance records."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

CAUSES = ("CARRIER_DELAY", "WEATHER_DELAY", "NAS_DELAY", "SECURITY_DELAY", "LATE_AIRCRAFT_DELAY")


def load(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype={"CRS_DEP_TIME": str, "CRS_ARR_TIME": str})
    df["FL_DATE"] = pd.to_datetime(df["FL_DATE"])
    for col in ("CRS_DEP_TIME", "CRS_ARR_TIME"):
        hours, minutes = df[col].str[:2].astype(int), df[col].str[2:].astype(int)
        df[col.replace("TIME", "MIN")] = hours * 60 + minutes
    return df


@dataclass(frozen=True)
class Leg:
    flight: str  # e.g. "LS1012 2026-09-14"
    origin: str
    dest: str
    dep_min: int  # scheduled, minutes after midnight
    arr_min: int
    dep_delay: int
    arr_delay: int
    causes: dict[str, float]

    @classmethod
    def of(cls, row: pd.Series) -> Leg:
        causes = {c: float(row[c]) for c in CAUSES if pd.notna(row[c])}
        return cls(
            f"{row['OP_CARRIER']}{row['OP_CARRIER_FL_NUM']} {row['FL_DATE']:%Y-%m-%d}",
            row["ORIGIN"],
            row["DEST"],
            int(row["CRS_DEP_MIN"]),
            int(row["CRS_ARR_MIN"]),
            int(row["DEP_DELAY"]),
            int(row["ARR_DELAY"]),
            causes,
        )
