"""Month arithmetic. Overlapping jobs count once and gaps stay visible."""
from __future__ import annotations

import re
from dataclasses import dataclass

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
_M = "|".join(MONTHS)
RANGE = re.compile(rf"\b(?P<m1>{_M})\s*(?P<y1>\d{{4}})?\s*(?:to|-|–|until|through)\s*(?P<m2>{_M})\s+(?P<y2>\d{{4}})", re.I)
SINCE = re.compile(rf"\b(?:since|(?:joined|started|began)\b[\w ,]*?\bin)\s+(?P<m>{_M})\s+(?P<y>\d{{4}})", re.I)


@dataclass(frozen=True)
class Interval:
    first: int   # months since year 0
    last: int    # inclusive
    source: str
    start: int
    end: int
    sentence: str = ""

    @property
    def months(self) -> int:
        return self.last - self.first + 1


def intervals(text: str, source: str = "") -> list[Interval]:
    out = []
    for m in RANGE.finditer(text):
        y2 = int(m["y2"])
        y1 = int(m["y1"]) if m["y1"] else y2
        first, last = y1 * 12 + MONTHS[m["m1"].lower()] - 1, y2 * 12 + MONTHS[m["m2"].lower()] - 1
        if last >= first:
            out.append(Interval(first, last, source, m.start(), m.end(), text))
    return out


def starts(text: str) -> list[tuple[int, int, int]]:
    return [(int(m["y"]) * 12 + MONTHS[m["m"].lower()] - 1, m.start(), m.end()) for m in SINCE.finditer(text)]


def union_months(spans: list[Interval]) -> int:
    return len({month for span in spans for month in range(span.first, span.last + 1)})


def gap_months(spans: list[Interval]) -> int:
    covered = {month for span in spans for month in range(span.first, span.last + 1)}
    return max(covered) - min(covered) + 1 - len(covered) if covered else 0
