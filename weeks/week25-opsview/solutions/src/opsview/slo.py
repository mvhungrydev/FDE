"""Service level objectives for P3, error budgets, and burn-rate alerts.

An SLO says what "good enough" means, e.g. 99% of tickets get a proposal without error
over 30 days. The 1% left over is the error budget. A burn rate says how fast you are
spending it: burn 1.0 spends exactly the budget over the whole window; burn 14.4 kept up
for one hour spends 2% of a 30-day budget (14.4 hours' worth of a 720-hour window).
Alerting on burn rate,
over a long and a short window together, pages on real trouble quickly and stays quiet
for blips (the multiwindow, multi-burn-rate method from Google's SRE Workbook).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    at: float  # unix seconds
    good: bool


@dataclass(frozen=True)
class SLO:
    name: str
    objective: float  # e.g. 0.99
    window_days: int = 30

    @property
    def budget(self) -> float:
        return 1 - self.objective


@dataclass(frozen=True)
class AlertRule:
    long_s: int
    short_s: int
    burn: float
    severity: str  # "page" or "ticket"


# The SRE Workbook's starting point, for a 30-day window.
RULES = (
    AlertRule(3600, 300, 14.4, "page"),  # 2% of the budget in 1 hour
    AlertRule(6 * 3600, 1800, 6.0, "page"),  # 5% in 6 hours
    AlertRule(3 * 86400, 6 * 3600, 1.0, "ticket"),
)  # 10% in 3 days


def error_rate(events: list[Event], now: float, seconds: int) -> float | None:
    window = [e for e in events if now - seconds < e.at <= now]
    if not window:
        return None
    return sum(not e.good for e in window) / len(window)


def burn_rate(slo: SLO, events: list[Event], now: float, seconds: int) -> float:
    """How many times faster than 'exactly on budget' errors arrived in this window."""
    rate = error_rate(events, now, seconds)
    return 0.0 if rate is None else rate / slo.budget


def alerts(
    slo: SLO, events: list[Event], now: float, rules: tuple[AlertRule, ...] = RULES
) -> list[str]:
    """Alerts firing now. A rule fires only when BOTH its windows burn above its rate: the
    long window proves it matters, the short one proves it is still happening."""
    firing = []
    for rule in rules:
        long_burn = burn_rate(slo, events, now, rule.long_s)
        short_burn = burn_rate(slo, events, now, rule.short_s)
        if long_burn >= rule.burn and short_burn >= rule.burn:
            firing.append(
                f"{rule.severity}: {slo.name} burning {long_burn:.1f}x over "
                f"{rule.long_s // 60} min (threshold {rule.burn}x)"
            )
    return firing


def budget_left(slo: SLO, events: list[Event], now: float) -> float:
    """Share of the window's error budget still unspent (negative when overspent)."""
    rate = error_rate(events, now, slo.window_days * 86400) or 0.0
    return 1 - rate / slo.budget
