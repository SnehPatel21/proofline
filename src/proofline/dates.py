"""Calendar arithmetic. Overlapping jobs count once, gaps stay visible, and a four-day event is not "two months"."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date, timedelta

MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}
MONTHS |= {name[:3]: number for name, number in MONTHS.items()} | {"sept": 9}
MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
WEEKDAY = "monday|tuesday|wednesday|thursday|friday|saturday|sunday"
MONTH_DAYS = 365.25 / 12


def _date(n: int, year: str = "") -> str:
    return rf"(?:(?P<d{n}>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?)?\b(?P<m{n}>{MONTH})\b\.?(?:\s+(?P<e{n}>\d{{1,2}})(?:st|nd|rd|th)?,)?(?:\s+(?P<y{n}>\d{{4}})){year}"


UP_TO = r"\s*(?:to|-|–|through|until|till)\s*(?:(?:(?<=until )|(?<=till ))(?!about |around |roughly |at least )[\w'’]+(?:\s+[\w'’]+){0,5}?\s+in\s+)?"      # "2019 until they closed in 2023"
RANGE = re.compile(rf"{_date(1, '?')}{UP_TO}{_date(2)}", re.I)
STARTED_LEFT = re.compile(
    rf"\b(?:started|joined|began|hired|first day|start(?:ing)? date|commenced)\b[^.;]{{0,60}}?{_date(1)}[^.;]{{0,40}}?\b(?:left|ended|finished|stopped|resigned|until|last day|end(?:ing)? date|leaving date)\b[^.;]{{0,30}}?{_date(2)}", re.I)
YEARS = re.compile(rf"(?<![\d/.-])(?P<y1>(?:19|20)\d\d){UP_TO}(?P<y2>(?:19|20)\d\d)(?![\d/-])(?!\s+[a-z]+s\b)")
SEASON = re.compile(r"(?<![\d/.-])(?P<y1>(?:19|20)\d\d)(?P<dash>[-–/])(?P<y2>\d\d)(?![\d/-])")      # "2015-16"
SINCE = re.compile(rf"\b(?:since|(?:joined|started|began|became|promoted|appointed|hired)\b[\w ,]*?\b(?:in|on))\s+{_date(1)}", re.I)
NOW_IS = re.compile(rf"\b(?:(?:it is|it's|it’s|today is|this is) now|(?:now|today)(?: it)?(?: is|'s|’s)|as of|to date|until (?:now|today)|up to (?:now|today))\s*[,:(]?\s*{_date(1)}", re.I)      # "since March 2022, now it is April 2024"
NAMED = re.compile(_date(1), re.I)
RESCHEDULED = re.compile(r"\b(?:mov(?:ed?|es|ing)|postpon\w+|push\w*|delay\w*|brought|bring\w*|reschedul\w+|shift(?:ed|ing)|slipp\w+|put back|changed)\b[^.;]{0,60}\bfrom\s+(?:the\s+)?$", re.I)      # "night shifts from June to August" were worked


@dataclass(frozen=True)
class Interval:
    first: date      # first day covered
    last: date       # last day covered
    source: str
    start: int
    end: int
    sentence: str = ""
    precision: str = "month"   # "day", "month" or "year": how exactly the source gives it

    @property
    def days(self) -> int:
        return (self.last - self.first).days + 1

    @property
    def months(self) -> int:
        """Whole months, counting both ends."""
        return round(self.days / MONTH_DAYS)

    @property
    def length(self) -> float:
        """Months from the first day to the last, both counted, with the days left over as a share of a month: 5 May to 28 July is 2.8."""
        after = self.last + timedelta(days=1)
        whole = (after.year - self.first.year) * 12 + after.month - self.first.month - (after.day < self.first.day)
        year, month = divmod(self.first.year * 12 + self.first.month - 1 + whole, 12)
        days = calendar.monthrange(year, month + 1)[1]
        return whole + (after - date(year, month + 1, min(self.first.day, days))).days / days

    @property
    def readings(self) -> tuple[int, int]:
        """The shortest and the longest number of months the wording allows. June to June is twelve months to some and thirteen to others."""
        slack = {"day": 0, "month": 1, "year": 24}[self.precision]
        return max(0, self.months - slack), self.months


def _month(name: str, year: int) -> int:
    return year * 12 + MONTHS[name.lower()] - 1


def _day(m: re.Match[str], n: int, year: int, last: bool) -> date | None:
    month, day = MONTHS[m[f"m{n}"].lower()], m[f"d{n}"] or m[f"e{n}"]
    try:
        return date(year, month, int(day) if day else calendar.monthrange(year, month)[1] if last else 1)
    except (ValueError, IndexError, calendar.IllegalMonthError):
        return None


def intervals(text: str, source: str = "") -> list[Interval]:
    out: list[Interval] = []

    def add(first: date | None, last: date | None, m: re.Match[str], precision: str, end: int = 0) -> None:
        if first and last and last >= first and not any(o.start < m.end() and m.start() < o.end for o in out):
            out.append(Interval(first, last, source, m.start(), end or m.end(), text, precision))

    for pattern in (RANGE, STARTED_LEFT):
        for m in pattern.finditer(text):
            if RESCHEDULED.search(text[:m.start()]):
                continue
            until = int(m["y2"])
            exact = (m["d1"] or m["e1"]) and (m["d2"] or m["e2"])
            add(_day(m, 1, int(m["y1"] or until), False), _day(m, 2, until, True), m, "day" if exact else "month")
    for m in YEARS.finditer(text):
        if not RESCHEDULED.search(text[:m.start()]):
            add(date(int(m["y1"]), 1, 1), date(int(m["y2"]), 12, 31), m, "year")
    for m in SEASON.finditer(text):
        first, last = int(m["y1"]), int(m["y1"][:2] + m["y2"])
        if first < last and (int(m["y2"]) > 12 or m["dash"] != "-"):       # "2010-12" may be December 2010
            add(date(first, 1, 1), date(last, 12, 31), m, "year")
    if now := NOW_IS.search(text):
        for m in SINCE.finditer(text):
            add(_day(m, 1, int(m["y1"]), False), _day(now, 1, int(now["y1"]), True), m, "month", now.end() if 0 <= now.start() - m.end() < 40 else 0)
    return sorted(out, key=lambda i: i.start)


def starts(text: str) -> list[tuple[int, int, int]]:
    return [(_month(m["m1"], int(m["y1"])), m.start(), m.end()) for m in SINCE.finditer(text)]


def months_named(text: str) -> set[int]:
    return {_month(m["m1"], int(m["y1"])) for m in NAMED.finditer(text)}


def _merged(spans: list[Interval]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for first, last in sorted((s.first.toordinal(), s.last.toordinal()) for s in spans):
        if out and first <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], last))
        else:
            out.append((first, last))
    return out


def union_months(spans: list[Interval]) -> int:
    return round(sum(b - a + 1 for a, b in _merged(spans)) / MONTH_DAYS)


def gap_months(spans: list[Interval]) -> int:
    parts = _merged(spans)
    return round(sum(later[0] - earlier[1] - 1 for earlier, later in zip(parts, parts[1:], strict=False)) / MONTH_DAYS)
