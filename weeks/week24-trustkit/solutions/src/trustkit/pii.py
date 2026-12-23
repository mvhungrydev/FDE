"""Find personal data, and pseudonymise it before it reaches a model.

Masking ("[email]") loses information the reply may need. Pseudonymising replaces each
value with a stable token ("<EMAIL_1>"), keeps the mapping on your side, and puts the
real values back into the draft for the human reviewer. The model never sees them.

Detectors are deliberately checked, not just pattern-matched: a 16-digit number is a card
number only if it passes the Luhn check; an SSN-shaped number is an SSN only if its parts
are ones the SSA actually issues. False positives annoy users; false negatives leak data.
"""

from __future__ import annotations

import hashlib  # noqa: F401 - used in TODO 2
import hmac  # noqa: F401 - used in TODO 2
import re
from dataclasses import dataclass, field

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
PHONE = re.compile(r"(?<![\w-])(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?![\w-])")
SSN = re.compile(r"\b(\d{3})-(\d{2})-(\d{4})\b")
CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")


def luhn_ok(number: str) -> bool:
    """The Luhn checksum used by payment card numbers."""
    digits = [int(d) for d in number if d.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False
    total = 0
    for i, d in enumerate(reversed(digits)):
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def ssn_ok(area: str, group: str, serial: str) -> bool:
    """SSA never issues area 000, 666 or 900-999, group 00 or serial 0000."""
    return (
        area not in ("000", "666")
        and not area.startswith("9")
        and group != "00"
        and serial != "0000"
    )


@dataclass(frozen=True)
class Finding:
    kind: str
    value: str
    start: int
    end: int


def find(text: str) -> list[Finding]:
    """Every piece of personal data in text, in order, without overlaps."""
    found: list[Finding] = []
    found += [Finding("EMAIL", m.group(), m.start(), m.end()) for m in EMAIL.finditer(text)]
    found += [
        Finding("SSN", m.group(), m.start(), m.end())
        for m in SSN.finditer(text)
        if ssn_ok(*m.groups())
    ]
    found += [
        Finding("CARD", m.group().strip(), m.start(), m.start() + len(m.group().strip()))
        for m in CARD.finditer(text)
        if luhn_ok(m.group())
    ]
    found += [Finding("PHONE", m.group(), m.start(), m.end()) for m in PHONE.finditer(text)]
    found.sort(key=lambda f: (f.start, -(f.end - f.start)))
    kept: list[Finding] = []
    for f in found:  # the longest match at a position wins
        if not kept or f.start >= kept[-1].end:
            kept.append(f)
    return kept


@dataclass
class Pseudonymizer:
    """One per ticket (or conversation). The key makes tokens unguessable across tickets."""

    key: bytes
    _forward: dict[str, str] = field(default_factory=dict)
    _back: dict[str, str] = field(default_factory=dict)
    _counts: dict[str, int] = field(default_factory=dict)

    def token(self, kind: str, value: str) -> str:
        """The same value always gets the same token within this pseudonymizer."""
        digest = hmac.new(self.key, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()
        if digest in self._forward:
            return self._forward[digest]
        self._counts[kind] = self._counts.get(kind, 0) + 1
        token = f"<{kind}_{self._counts[kind]}>"
        self._forward[digest] = token
        self._back[token] = value
        return token

    def hide(self, text: str) -> str:
        out, last = [], 0
        for f in find(text):
            out += [text[last : f.start], self.token(f.kind, f.value)]
            last = f.end
        return "".join(out) + text[last:]

    def reveal(self, text: str) -> str:
        """Put the real values back, for the human reviewer only."""
        return re.sub(r"<[A-Z]+_\d+>", lambda m: self._back.get(m.group(), m.group()), text)
