"""Turning "last night's shift" into two instants. The clock, the timezone and the shift calendar are inputs."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone, tzinfo

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
_M = "|".join(MONTHS)
_D = rf"(?P<d>\d{{1,2}})\s+(?P<m>{_M})(?:\s+(?P<y>\d{{4}}))?"
DATE = re.compile(rf"\b{_D}", re.I)
CLOCK_RANGE = re.compile(r"(?:from|between)\s+(?P<a>\d{1,2}:\d{2})\s+(?:to|and|until)\s+(?P<b>\d{1,2}:\d{2})", re.I)
DATED_RANGE = re.compile(
    rf"(?:from|between)\s+(?P<d1>\d{{1,2}})\s+(?P<m1>{_M})(?:\s+(?P<y1>\d{{4}}))?\s+(?P<t1>\d{{1,2}}:\d{{2}})\s+(?:to|and|until)\s+"
    rf"(?P<d2>\d{{1,2}})\s+(?P<m2>{_M})(?:\s+(?P<y2>\d{{4}}))?\s+(?P<t2>\d{{1,2}}:\d{{2}})", re.I)
LAST_N = re.compile(r"\b(?:last|past|previous)\s+(?P<n>\d+)\s+(?P<u>hour|day|week)s?\b", re.I)
SHIFT = re.compile(r"\b(?P<name>night|morning|evening|day|afternoon)(?:'s)?\s+shift\b|\blast (?P<last>night)(?:'s)?(?:\s+shift)?\b", re.I)


@dataclass
class Plant:
    """Everything a time question depends on, frozen."""
    clock: datetime | None = None
    zone: tzinfo | None = None
    shifts: dict[str, tuple[time, time]] = field(default_factory=dict)

    @property
    def now(self) -> datetime | None:
        return self.clock.astimezone(self.zone) if self.clock and self.zone else self.clock


@dataclass(frozen=True)
class Window:
    start: datetime | None = None
    end: datetime | None = None
    problem: str = ""      # why no window could be worked out
    basis: str = ""

    @property
    def known(self) -> bool:
        return self.start is not None


def _at(day: datetime, clock: str | time) -> datetime:
    value = time.fromisoformat(clock.zfill(5)) if isinstance(clock, str) else clock
    return day.replace(hour=value.hour, minute=value.minute, second=0, microsecond=0)


def shift_window(plant: Plant, name: str, day: datetime) -> Window:
    """The shift that starts on the given plant-local day. A night shift ends on the next one."""
    if name not in plant.shifts:
        return Window(problem=f"The {name} shift is not in the shift calendar.")
    begin, finish = plant.shifts[name]
    start = _at(day, begin)
    end = _at(day if finish > begin else day + timedelta(days=1), finish)
    return Window(start, end, basis=f"{name} shift {begin:%H:%M} to {finish:%H:%M}, starting {start:%d %b %Y}")


def window(question: str, plant: Plant) -> Window | None:
    """The [from, to) window a question asks for. None means the question names no window."""
    zone, now = plant.zone, plant.now
    if m := DATED_RANGE.search(question):
        if zone is None:
            return Window(problem="The plant timezone is not recorded.")
        year = int(m["y2"] or m["y1"] or (now.year if now else 0)) or None
        if year is None:
            return Window(problem="The year is not stated.")
        first = datetime(int(m["y1"] or year), MONTHS[m["m1"].lower()], int(m["d1"]), tzinfo=zone)
        second = datetime(int(m["y2"] or year), MONTHS[m["m2"].lower()], int(m["d2"]), tzinfo=zone)
        return Window(_at(first, m["t1"]), _at(second, m["t2"]), basis="explicit dates and times")
    day = None
    if m := DATE.search(question):
        if zone is None:
            return Window(problem="The plant timezone is not recorded.")
        year = int(m["y"]) if m["y"] else now.year if now else None
        if year is None:
            return Window(problem="The year is not stated.")
        day = datetime(year, MONTHS[m["m"].lower()], int(m["d"]), tzinfo=zone)
    elif re.search(r"\byesterday\b", question, re.I):
        if now is None:
            return Window(problem="'Yesterday' needs a clock.")
        day = _at(now, "00:00") - timedelta(days=1)
    elif re.search(r"\btoday\b", question, re.I):
        if now is None:
            return Window(problem="'Today' needs a clock.")
        day = _at(now, "00:00")
    if m := SHIFT.search(question):
        name = (m["name"] or m["last"]).lower()
        if name not in plant.shifts:
            return Window(problem=f"The {name} shift is not in the shift calendar.")
        if day is not None:
            return shift_window(plant, name, day)
        if now is None:
            return Window(problem="A relative shift needs a clock.")
        # Latest instance that has already finished.
        for back in range(3):
            candidate = shift_window(plant, name, _at(now, "00:00") - timedelta(days=back))
            if candidate.end <= now:
                return candidate
    if m := CLOCK_RANGE.search(question):
        if day is None:
            return Window(problem="The times are given without a date.")
        return Window(_at(day, m["a"]), _at(day, m["b"]), basis="explicit times")
    if day is not None:
        return Window(day, day + timedelta(days=1), basis=f"plant-local day {day:%d %b %Y}")
    if m := LAST_N.search(question):
        if now is None:
            return Window(problem="A rolling window needs a clock.")
        span = timedelta(**{m["u"].lower() + "s": int(m["n"])})
        return Window(now - span, now, basis=f"last {m['n']} {m['u']}s from the clock")
    if m := re.search(r"\b(this|last) (week|month)\b", question, re.I):
        if now is None:
            return Window(problem="A relative period needs a clock.")
        midnight = _at(now, "00:00")
        if m[2].lower() == "week":
            monday = midnight - timedelta(days=now.weekday())
            pair = (monday, now) if m[1].lower() == "this" else (monday - timedelta(days=7), monday)
        else:
            first = midnight.replace(day=1)
            pair = (first, now) if m[1].lower() == "this" else ((first - timedelta(days=1)).replace(day=1), first)
        return Window(*pair, basis=f"{m[1].lower()} calendar {m[2].lower()}, plant time")
    return None


def fixed_offset(text: str) -> tzinfo:
    sign, hours, minutes = re.fullmatch(r"([+-])(\d{2}):(\d{2})", text).groups()
    delta = timedelta(hours=int(hours), minutes=int(minutes))
    return timezone(-delta if sign == "-" else delta)
