"""Before you trust a judge, measure it against people.

Raw agreement flatters a judge on lopsided data (if 90% of answers are correct, a judge
that always says "correct" agrees 90% of the time). Cohen's kappa corrects for the
agreement you'd get by chance: 1 is perfect, 0 is chance, below 0 is worse than chance.
Roughly: above 0.8 strong, 0.6-0.8 substantial, below 0.4 don't use it.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field


@dataclass
class Agreement:
    n: int
    accuracy: float
    kappa: float
    confusion: Counter = field(default_factory=Counter)  # (human, judge) -> count


def cohen_kappa(human: list[str], judge: list[str]) -> float:
    n = len(human)
    if n == 0:
        return 0.0
    observed = sum(h == j for h, j in zip(human, judge, strict=True)) / n
    h_counts, j_counts = Counter(human), Counter(judge)
    expected = sum(h_counts[label] * j_counts[label] for label in h_counts) / (n * n)
    if expected == 1.0:
        return 1.0
    return (observed - expected) / (1 - expected)


def agreement(human: list[str], judge: list[str]) -> Agreement:
    n = len(human)
    return Agreement(
        n=n,
        accuracy=sum(h == j for h, j in zip(human, judge, strict=True)) / n,
        kappa=cohen_kappa(human, judge),
        confusion=Counter(zip(human, judge, strict=True)),
    )


def format_agreement(name: str, a: Agreement, labels: list[str]) -> str:
    width = max(len(x) for x in labels) + 2
    lines = [
        f"== {name}: {a.n} items, agreement {a.accuracy:.1%}, Cohen's kappa {a.kappa:.2f}",
        "human \\ judge".ljust(width + 6) + "".join(x.ljust(width) for x in labels),
    ]
    for h in labels:
        lines.append(
            f"{h:<{width + 6}}" + "".join(str(a.confusion[(h, j)]).ljust(width) for j in labels)
        )
    return "\n".join(lines)
