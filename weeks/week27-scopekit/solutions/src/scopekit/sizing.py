"""Is it worth building? A sizing the customer's finance person can check.

Every input is a range (low, high) because in discovery you never know a number
exactly. The result is a range too: if even the low case pays back, say so; if only
the high case does, say that.
"""

from __future__ import annotations

from dataclasses import dataclass

Range = tuple[float, float]


@dataclass(frozen=True)
class Inputs:
    items_per_year: Range  # claims, tickets, documents...
    share_in_scope: Range  # fraction the first version handles (0..1)
    minutes_saved: Range  # per item in scope
    loaded_cost_per_hour: Range  # what an hour of the people doing it costs
    run_cost_per_item: Range  # model, infrastructure, review time added
    build_cost: Range  # one-off


@dataclass(frozen=True)
class Result:
    yearly_saving: Range
    yearly_run_cost: Range
    net_per_year: Range
    payback_months: tuple[float | None, float | None]  # None: never pays back


def size(i: Inputs) -> Result:
    def case(pick_benefit: int, pick_cost: int) -> tuple[float, float, float, float | None]:
        in_scope = i.items_per_year[pick_benefit] * i.share_in_scope[pick_benefit]
        hours = in_scope * i.minutes_saved[pick_benefit] / 60
        saving = hours * i.loaded_cost_per_hour[pick_benefit]
        run = in_scope * i.run_cost_per_item[pick_cost]
        net = saving - run
        payback = i.build_cost[pick_cost] / net * 12 if net > 0 else None
        return saving, run, net, payback

    low, high = case(0, 1), case(1, 0)
    return Result((low[0], high[0]), (low[1], high[1]), (low[2], high[2]), (low[3], high[3]))


def verdict(result: Result) -> str:
    low, high = result.payback_months
    if low is not None and low <= 12:
        return f"pays back within a year even in the low case ({low:.1f} months)"
    if high is not None and high <= 12:
        months = "never" if low is None else f"{low:.0f} months"
        return (
            f"pays back within a year only in the high case ({high:.0f} months; low case "
            f"{months}): find out which inputs are true"
        )
    return "does not pay back within a year: narrow the scope or stop"
