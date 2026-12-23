"""delaydesk why TAIL DATE FLIGHT  |  delaydesk eval  |  delaydesk train [--cutoff DATE]"""

from __future__ import annotations

import argparse
from pathlib import Path

from delaydesk import model
from delaydesk.causes import explain, reported_cause
from delaydesk.chain import day_of, trace
from delaydesk.evals import agreement
from delaydesk.flights import Leg, load


def evaluate(path: Path, limit: int = 200):
    df = load(path)
    late = df[df["ARR_DELAY"] >= 15].sort_values(["FL_DATE", "TAIL_NUM", "CRS_DEP_MIN"])
    pairs = []
    for _, row in late.head(limit).iterrows():
        legs = day_of(df, row["TAIL_NUM"], f"{row['FL_DATE']:%Y-%m-%d}")
        leg = Leg.of(row)
        pairs.append((explain(trace(legs, leg.flight)), reported_cause(leg.causes)))
    return agreement(pairs)


def main() -> None:
    parser = argparse.ArgumentParser(prog="delaydesk")
    parser.add_argument("command", choices=["why", "eval", "train"])
    parser.add_argument("args", nargs="*")
    parser.add_argument("--data", type=Path, default=Path("data/flights.csv"))
    parser.add_argument("--cutoff", default="2026-11-15")
    a = parser.parse_args()
    if a.command == "why":
        tail, day, flight = a.args
        e = explain(trace(day_of(load(a.data), tail, day), f"{flight} {day}"))
        print(
            f"{e.flight}: {e.arr_delay} min late; chain {' -> '.join(e.chain)}; "
            f"root cause {e.root_cause}; carried in {e.inherited} min"
        )
    elif a.command == "eval":
        r = evaluate(a.data)
        print(f"agreement with reported causes: {r.rate:.0%} of {r.n} delayed flights")
        for (reported, explained), n in r.confusion.most_common():
            print(f"  reported {reported!s:14} explained {explained!s:14} {n}")
    else:
        _, r = model.train(load(a.data), a.cutoff)
        print(
            f"test AUC {r.auc} (late base rate {r.base_rate:.0%}); "
            f"train {r.train_rows} rows, test {r.test_rows} rows"
        )
