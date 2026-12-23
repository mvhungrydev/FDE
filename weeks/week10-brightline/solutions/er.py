"""Entity resolution: which CRM customer is which billing account?

Pipeline: normalise -> block (cheap candidate pairs) -> score -> decide -> evaluate.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from rapidfuzz import fuzz

LEGAL_WORDS = {
    "llc",
    "inc",
    "incorporated",
    "co",
    "company",
    "ltd",
    "limited",
    "corp",
    "corporation",
    "group",
    "grp",
}

MATCH_AT = 0.70
REVIEW_AT = 0.60


def normalise_name(name: str) -> str:
    """'Oak Plumbing, L.L.C.' -> 'oak plumbing'; '& Sons' -> 'and sons'."""
    text = name.lower().replace(".", "").replace("&", " and ")
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return " ".join(word for word in text.split() if word not in LEGAL_WORDS)


def normalise_phone(phone: str) -> str:
    """Keep the last 10 digits; '' if there aren't 10."""
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 10 else ""


def normalise_zip(zip_code: str) -> str:
    digits = re.sub(r"\D", "", zip_code)
    return digits[:5] if len(digits) >= 5 else ""


@dataclass(frozen=True)
class Record:
    id: str
    name: str
    zip: str
    phone: str

    @classmethod
    def from_raw(cls, id_: str, raw: dict[str, str]) -> Record:
        return cls(
            id_,
            normalise_name(raw["name"]),
            normalise_zip(raw["zip"]),
            normalise_phone(raw["phone"]),
        )


def blocking_keys(record: Record) -> set[str]:
    """Several cheap keys. A true pair only needs to share ONE of them to be compared."""
    keys = set()
    if record.zip:
        keys.add(f"zip:{record.zip}")
    if record.phone:
        keys.add(f"phone:{record.phone}")
    words = record.name.split()
    if len(words) >= 2:
        keys.add(f"name:{words[0]}:{words[1][:3]}")
    elif words:
        keys.add(f"name:{words[0]}")
    return keys


def candidate_pairs(left: Iterable[Record], right: Iterable[Record]) -> set[tuple[str, str]]:
    index: dict[str, list[str]] = defaultdict(list)
    for record in right:
        for key in blocking_keys(record):
            index[key].append(record.id)
    pairs: set[tuple[str, str]] = set()
    for record in left:
        for key in blocking_keys(record):
            for other in index.get(key, ()):
                pairs.add((record.id, other))
    return pairs


def score(a: Record, b: Record) -> float:
    """0..1. Name similarity carries half the weight; zip and phone a quarter each."""
    name = fuzz.token_sort_ratio(a.name, b.name) / 100
    same_zip = 1.0 if a.zip and a.zip == b.zip else 0.0
    same_phone = 1.0 if a.phone and a.phone == b.phone else 0.0
    return 0.5 * name + 0.25 * same_zip + 0.25 * same_phone


@dataclass(frozen=True)
class Decision:
    matches: dict[str, str]  # left id -> right id
    review: list[tuple[str, str, float]]  # for a human to look at


def resolve(left: list[Record], right: list[Record]) -> Decision:
    """Score every candidate, then accept the best pairs one-to-one."""
    by_left = {r.id: r for r in left}
    by_right = {r.id: r for r in right}
    scored = [(score(by_left[a], by_right[b]), a, b) for a, b in candidate_pairs(left, right)]
    scored.sort(key=lambda item: (-item[0], item[1], item[2]))
    matches: dict[str, str] = {}
    used_right: set[str] = set()
    review: list[tuple[str, str, float]] = []
    for value, a, b in scored:
        if a in matches or b in used_right:
            continue
        if value >= MATCH_AT:
            matches[a] = b
            used_right.add(b)
        elif value >= REVIEW_AT:
            review.append((a, b, round(value, 3)))
    # A pair parked for review is moot if either side was matched later on.
    review = [(a, b, v) for a, b, v in review if a not in matches and b not in used_right]
    return Decision(matches, review)


def evaluate(predicted: set[tuple[str, str]], truth: set[tuple[str, str]]) -> dict[str, float]:
    true_positives = len(predicted & truth)
    precision = true_positives / len(predicted) if predicted else 0.0
    recall = true_positives / len(truth) if truth else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}
