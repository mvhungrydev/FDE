"""A delay-risk model the agent can call: will this flight arrive 15+ minutes late?

Two rules make it honest: split by time (train on the past, test on the future), and use
only what is known before the flight leaves.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from delaydesk.flights import CAUSES

LABEL = "late"
# Known only after departure or arrival: never a feature.
AFTER_THE_FACT = {"DEP_DELAY", "ARR_DELAY", *CAUSES}
FEATURES = [
    "dep_hour",
    "dow",
    "origin",
    "dest",
    "block_min",
    "leg_of_day",
    "turn_min",
    "WEATHER_FORECAST_BAD",
]
CATEGORICAL = ["origin", "dest"]


def features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.sort_values(["TAIL_NUM", "FL_DATE", "CRS_DEP_MIN"]).copy()
    by_day = out.groupby(["TAIL_NUM", "FL_DATE"])
    out["dep_hour"] = out["CRS_DEP_MIN"] // 60
    out["dow"] = out["FL_DATE"].dt.day_of_week
    out["origin"] = out["ORIGIN"].astype("category")
    out["dest"] = out["DEST"].astype("category")
    out["block_min"] = out["CRS_ELAPSED_TIME"]
    out["leg_of_day"] = by_day.cumcount()
    out["turn_min"] = (out["CRS_DEP_MIN"] - by_day["CRS_ARR_MIN"].shift()).fillna(600)
    out[LABEL] = (out["ARR_DELAY"] >= 15).astype(int)
    return out


def check_features(names: list[str]) -> list[str]:
    """Features that leak the answer: after-the-fact columns, or anything derived from them
    (a name containing DELAY)."""
    return [n for n in names if n in AFTER_THE_FACT or "DELAY" in n.upper() or n == LABEL]


def split_by_time(df: pd.DataFrame, cutoff: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train on flights before `cutoff`, test on flights on or after it."""
    day = pd.Timestamp(cutoff)
    train, test = df[df["FL_DATE"] < day], df[df["FL_DATE"] >= day]
    if train.empty or test.empty:
        raise ValueError(f"cutoff {cutoff} leaves an empty train or test set")
    return train, test


@dataclass
class Report:
    auc: float
    base_rate: float  # share of test flights that were late
    train_rows: int
    test_rows: int


def train(
    df: pd.DataFrame, cutoff: str, names: list[str] = FEATURES, seed: int = 0
) -> tuple[HistGradientBoostingClassifier, Report]:
    leaks = check_features(names)
    if leaks:
        raise ValueError(f"these features leak the answer: {leaks}")
    data = features(df)
    tr, te = split_by_time(data, cutoff)
    model = HistGradientBoostingClassifier(
        max_iter=200,
        learning_rate=0.05,
        random_state=seed,
        categorical_features=[n in CATEGORICAL for n in names],
    )
    model.fit(tr[names], tr[LABEL])
    scores = model.predict_proba(te[names])[:, 1]
    return model, Report(
        round(roc_auc_score(te[LABEL], scores), 3),
        round(float(te[LABEL].mean()), 3),
        len(tr),
        len(te),
    )
