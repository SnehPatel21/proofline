"""Turning "last night's shift" into two instants. The clock, the timezone and the shift calendar are inputs.

The time words of a request become a short pattern: "yesterday from 08:00 to 10:00" is DfT-T. Only the patterns in
`_build` are answered. A time word that is left over ("Tuesday", "the first half of", "ago") means the request was not
fully understood, and then the operator is asked. Nothing falls back to a nearby window.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, timezone, tzinfo
from typing import Any

from ..dates import MONTH, MONTHS, WEEKDAY
from ..quantity import WORDS, number_from_words

MIDNIGHT = 24 * 60
_N = rf"\d+(?:\.\d+)?|half an|an?|(?:{WORDS})(?:[ -](?:{WORDS}))?"
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?"
_ON = rf"(?:\b({WEEKDAY}|mon|tues?|wed|thu(?:rs?)?|fri|sat|sun)\b\.?,?\s+(?:the\s+)?)?"
_SHIFTS = "night|morning|evening|day|afternoon|graveyard|swing|twilight|back|early|late|first|second|third"
_LONG = r"minutes?|mins?|hours?|hrs?|h|days?"

# Words about time that do not limit the window: bucket sizes, delays, and "before correction".
LATENESS = re.compile(
    rf"(?:\b(?:at least|more than|over|by|upwards of|a minimum of)\s+)*\b(?P<n>{_N})\s*\+?\s*(?P<u>{_LONG})(?:\s+or\s+(?:more|longer|later))?"
    rf"\s+(?:late\b|after\s+(?:the\s+(?:reading|observation|event|round|time)\b|they\b|being\b|it\b))"
    rf"|\blate\s+by\s+(?:(?:at least|more than|over)\s+)*(?P<n2>{_N})\s*(?P<u2>{_LONG})\b(?:\s+or\s+(?:more|longer))?", re.I)
SKIP = re.compile(
    r"\b(?:hour by hour|day by day|shift by shift|week by week|(?:every|each|per|by)\s+(?:hour|day|shift|week|month)\b(?!\s+shift)|hourly|daily|weekly|monthly"
    r"|(?:\d+|one)[- ](?:minute|hour|day)\s+(?:buckets?|averages?|means?|intervals?|steps?)|(?:hour|day|shift|week|month)\s+(?:buckets?|averages?|means?)"
    r"|which\s+shifts?|(?:compare|across|between|all)\s+(?:the\s+)?shifts|shift\s+(?:logs?|reports?|supervisors?|summar\w+|notes?|handovers?|entries|schedules?|codes?|rota)"
    r"|(?:before|after)\s+(?:the\s+|any\s+)?(?:corrections?|amendments?))\b", re.I)
RECORDED_LATE = re.compile(
    r"\b(?:entries|readings|records|values|results|logs|rounds|anything|anybody|anyone|who|people|operators|crews?)\b.{0,50}?"
    r"\b(?:record|enter|typ|log|key|fill|writ|wrote|made|submit|put|captur)\w*\b.{0,25}?\b(?P<late>late(?:ly|r)?)\b", re.I)

ISO = re.compile(r"\b(\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?)\s?(Z|[+-]\d\d:?\d\d)(?![\d:])", re.I)
ZONE = re.compile(r"\b(?:(?:UTC|GMT)\s*(?P<offset>[+-]\d{1,2}(?::?\d\d)?)?(?![\w:])|Zulu\b(?: time)?)|(?<=\d)Z\b|\b(?P<plant>(?:plant|site)(?:[- ]local)?[- ]time|local time)\b", re.I)
CIVIL_ZONE = re.compile(r"\b(?:IST|CEST|CET|EST|EDT|PST|PDT|CST|CDT|MST|MDT|BST|JST|SGT|AEST|AEDT|EEST|EET|WEST|WET|MSK|PKT)\b")
DAY_BEFORE = re.compile(r"\b(?:the\s+)?day before yesterday\b", re.I)
SPANS = [re.compile(p, re.I) for p in [      # two days that share a month
    rf"(?<![\d:.]){_DAY}\s*(?:-|–|—|to|and|until|till|through)\s*(?:the\s+)?{_DAY}\s+(?:of\s+)?({MONTH})\b\.?(?:,?\s+(\d{{4}})\b(?!:))?",
    rf"\b({MONTH})\b\.?\s+{_DAY}\s*(?:-|–|—|to|and|until|till|through)\s*{_DAY}(?!\d|:|\.\d|\s?(?:%|am\b|pm\b)|\s+(?:{MONTH})\b)(?:,?\s+(\d{{4}})\b(?!:))?"]]
DATES = [re.compile(p, re.I) for p in [
    rf"{_ON}\b(\d{{4}})-(\d\d)-(\d\d)(?!\d)",
    rf"{_ON}(?<![\d:.]){_DAY}\s+(?:of\s+)?({MONTH})\b\.?(?:,?\s+(\d{{4}})\b(?!:))?",
    rf"{_ON}\b({MONTH})\b\.?\s+(?:the\s+)?{_DAY}(?!\d|:|\.\d|\s?%|\s?(?:am|pm)\b)(?:,?\s+(\d{{4}})\b(?!:))?"]]
RELATIVE_DAY = re.compile(r"\b(yesterday|today)\b", re.I)
ROLLING = re.compile(rf"\b(?P<which>last|past|previous|preceding)\s+(?:(?P<n>{_N})[\s-]*)?(?P<u>{_LONG}|weeks?)\b", re.I)
PERIOD = re.compile(r"\b(?P<which>this|current|last|previous)\s+(?:calendar\s+|full\s+|whole\s+)?(?P<u>week|month)\b", re.I)
LAST_NIGHT = re.compile(r"\blast\s+night(?:['’]s)?(?:\s+shift)?\b", re.I)
SHIFT = re.compile(
    rf"\b(?:(?P<when>every|each|all|both|any|last|previous|latest|most recent|this|current|ongoing|running|next|same)\s+)?(?:(?P<name>{_SHIFTS})(?:['’]s)?\s+)?shift\b(?:['’]s)?", re.I)
CLOCK = re.compile(r"(?<![\d:.+])T?(\d{1,2}):(\d\d)(?::\d\d)?(?![\d:])\s*([ap]\.?m\b\.?)?(?:\s*(?:hrs?|hours|h)\b)?|(?<![\d:.+])(\d{1,2})\s*([ap]\.?m\b\.?)|\b(noon|midday)\b", re.I)
UNTIL_NOW = re.compile(r"\b(?:to|until|till|up to)\s+(?:now|the present|date)\b", re.I)

JOIN = re.compile(r"[\s,]*(?:to|until|till|and|up to|through|-|–|—)[\s,]*(?:(?:on|the|at)\s+)*", re.I)
LEAD = re.compile(r"\b(from|between|since)\s+(?:(?:on|the|at)\s+)*$", re.I)
STRAY = re.compile(
    r"\b(until|till|before|after|by|up to|to|beyond|early|late|mid|(?:end|start|beginning|middle|rest|remainder|half|part|most|(?:first|second|last|other|latter) (?:half|part|quarter|hours?|days?|minutes?)) of"
    r"|half|around|about|roughly|except(?: for)?|excluding|apart from|not|but)[\s-]+(?:(?:on|the|at|for|during)\s+)*$", re.I)
LEFTOVER = re.compile(
    rf"\b(?:{WEEKDAY}|{'|'.join(m for m in MONTHS if len(m) > 3 and m != 'sept')}|(?:in|of|during|since|until|for|last|this|next|early|late|mid|by)\s+may|(?-i:Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept?|Oct|Nov|Dec)"
    r"|minutes?|mins|hours?|hrs?|days?|weeks?|weekends?|fortnights?|months?|quarters?|years?|shifts?|mornings?|afternoons?|evenings?|nights?|overnight|midnight|tonight|tomorrow|ago|since|until|till|o['’]clock"
    r"|(?:in|during|for|of)\s+(?:19|20)\d\d)\b|\b(?:before|after)\s+(?=\d)|\d{1,2}:\d\d|\d+\s*[ap]\.?m\b|\d{1,2}/\d{1,2}(?:/\d{2,4})?", re.I)


@dataclass
class Plant:
    """Everything a time question depends on, frozen."""
    clock: datetime | None = None
    zone: tzinfo | None = None
    shifts: dict[str, tuple[int, int]] = field(default_factory=dict)    # minutes after midnight
    problem: str = ""                                                   # why the clock or the zone on the record cannot be used

    @property
    def now(self) -> datetime | None:
        return self.clock.astimezone(self.zone) if self.clock and self.zone else self.clock


@dataclass(frozen=True)
class Window:
    start: datetime | None = None
    end: datetime | None = None
    problem: str = ""      # why no window could be worked out
    basis: str = ""
    now: datetime | None = None

    @property
    def known(self) -> bool:
        return self.start is not None

    def accepts(self, start: datetime, end: datetime) -> bool:
        """Any end after the clock returns the same rows, because nothing has been recorded there yet."""
        return start == self.start and (end == self.end or self.now is not None and min(end, self.end) >= self.now)


@dataclass(frozen=True)
class _Word:
    kind: str       # D day, E two days in one month, T time, I instant, S shift, N last so many, P calendar period, W until now
    start: int
    end: int
    value: Any


class Unclear(ValueError):
    """The request can be read in more than one way, or not at all. The message goes to the operator."""


def minutes(text: str) -> int:
    """"06:30" as minutes after midnight. "24:00" is the end of the day."""
    hours, rest = (int(part) for part in text.split(":")[:2])
    if not (0 <= hours < 24 and 0 <= rest < 60 or (hours, rest) == (24, 0)):
        raise Unclear(f"{text} is not a time.")
    return hours * 60 + rest


def fixed_offset(text: str) -> tzinfo:
    """"+05:30", "+0530" or "+5"."""
    sign, hours, rest = re.fullmatch(r"([+-])(\d{1,2}):?(\d\d)?", text).groups()
    delta = timedelta(hours=int(hours), minutes=int(rest or 0))
    if delta > timedelta(hours=14):
        raise Unclear(f"UTC{text} is not a timezone.")
    return timezone(-delta if sign == "-" else delta)


def _number(text: str) -> float:
    low = text.lower()
    return float(low) if low[0].isdigit() else 0.5 if low.startswith("half") else 1.0 if low in ("a", "an") else number_from_words(low)


def _span(count: float, unit: str) -> timedelta:
    return timedelta(**{{"m": "minutes", "h": "hours", "d": "days", "w": "weeks"}[unit[0].lower()]: count})


def _blank(text: str, start: int, end: int) -> str:
    return text[:start] + " " * (end - start) + text[end:]


def lateness(question: str) -> int | None:
    """"more than four hours after the reading" is 240 minutes. None when the request states no delay, or two different ones."""
    found = {round(_span(_number(m["n"] or m["n2"]), m["u"] or m["u2"]).total_seconds() / 60) for m in LATENESS.finditer(question)}
    return found.pop() if len(found) == 1 else None


# --- reading ------------------------------------------------------------------------------------------------

def _words(text: str) -> tuple[list[_Word], str, list[re.Match[str]]]:
    """Every time expression, the text without them, and the timezones that were named."""
    for m in [*LATENESS.finditer(text), *SKIP.finditer(text)]:
        text = _blank(text, *m.span())
    if m := RECORDED_LATE.search(text):
        text = _blank(text, *m.span("late"))
    found: list[_Word] = []

    def take(kind: str, pattern: re.Pattern[str], value: Any) -> None:
        nonlocal text
        for m in list(pattern.finditer(text)):
            read = value(m)
            if read is not None:
                found.append(_Word(kind, *m.span(), read))
                text = _blank(text, *m.span())

    def month(name: str) -> int:
        return MONTHS[name.lower()]

    take("I", ISO, lambda m: datetime.fromisoformat(m[1].replace(" ", "T") + ("+00:00" if m[2] in "Zz" else m[2])))
    zones = list(ZONE.finditer(text))
    for m in zones:
        text = _blank(text, *m.span())
    take("D", DAY_BEFORE, lambda m: -2)
    take("E", SPANS[0], lambda m: (int(m[1]), int(m[2]), month(m[3]), int(m[4]) if m[4] else None))
    take("E", SPANS[1], lambda m: (int(m[2]), int(m[3]), month(m[1]), int(m[4]) if m[4] else None))
    take("D", DATES[0], lambda m: (m[1], int(m[4]), int(m[3]), int(m[2])))
    take("D", DATES[1], lambda m: (m[1], int(m[2]), month(m[3]), int(m[4]) if m[4] else None))
    take("D", DATES[2], lambda m: (m[1], int(m[3]), month(m[2]), int(m[4]) if m[4] else None))
    take("D", RELATIVE_DAY, lambda m: -1 if m[1].lower() == "yesterday" else 0)
    take("S", LAST_NIGHT, lambda m: ("last night", "night"))
    take("S", SHIFT, lambda m: ((m["when"] or "").lower(), (m["name"] or "").lower()) if m["when"] or m["name"] else None)
    take("P", PERIOD, lambda m: ("this" if m["which"].lower() in ("this", "current") else "last", m["u"].lower()))
    # "The last day" can be yesterday or 24 hours, so without a number only an hour or "the past ..." is clear.
    take("N", ROLLING, lambda m: (_number(m["n"] or "a"), m["u"]) if m["n"] or m["which"].lower() == "past" or m["u"].lower().startswith("h") else None)
    take("W", UNTIL_NOW, lambda m: True)
    take("T", CLOCK, _clock)
    return sorted(found, key=lambda w: w.start), text, zones


def _clock(m: re.Match[str]) -> int:
    if m[6]:
        return 12 * 60
    hour, rest, half = int(m[1] or m[4]), int(m[2] or 0), (m[3] or m[5] or "")[:1].lower()
    if half:
        if not 1 <= hour <= 12:
            raise Unclear(f"{m.group().strip()} is not a time.")
        hour = hour % 12 + (12 if half == "p" else 0)
    return minutes(f"{hour}:{rest:02}")


def _pattern(words: list[_Word], text: str) -> tuple[str, str]:
    """The words as letters, with f for "from" or "between", s for "since" and a dash for a joining word. Then the text nobody has used yet."""
    out, last = "", 0
    for index, word in enumerate(words):
        gap = text[last:word.start]
        if index and JOIN.fullmatch(gap):
            out, text = out + "-", _blank(text, last, word.start)
        elif lead := LEAD.search(gap):
            out, text = out + ("s" if lead[1].lower() == "since" else "f"), _blank(text, last + lead.start(), word.start)
        elif stray := STRAY.search(gap):
            raise Unclear(f"'{' '.join(gap[stray.start():].split())}' leaves the time window open.")
        out, last = out + word.kind, word.end
    return out, text


def window(question: str, plant: Plant) -> Window | None:
    """The [from, to) window a request asks for. None means it names no time at all."""
    try:
        words, rest, zones = _words(question)
        if not words and not LEFTOVER.search(rest):
            return None
        if civil := CIVIL_ZONE.search(rest):
            raise Unclear(f"{civil.group()} is used for more than one timezone. An offset such as UTC+05:30 is needed.")
        named = {m.group("offset") or "UTC" for m in zones if not m.group("plant")}
        if len(named) > 1 or named and any(m.group("plant") for m in zones):
            raise Unclear("Two timezones are named.")
        pattern, rest = _pattern(words, rest)
        if left := LEFTOVER.search(rest):
            raise Unclear(f"'{' '.join(left.group().split())}' leaves the time window open.")
        if named and "S" in pattern:
            raise Unclear("Shifts run in plant time, so a second timezone makes the window unclear.")
        if named:
            offset = named.pop()
            plant = replace(plant, zone=UTC if offset == "UTC" else fixed_offset(offset))
        return _build(pattern, [w.value for w in words], plant)
    except Unclear as problem:
        return Window(problem=str(problem))
    except (ValueError, OverflowError):
        return Window(problem="The request names a date or time that does not exist.")


# --- building -----------------------------------------------------------------------------------------------

def _zone(plant: Plant) -> tzinfo:
    if plant.zone is None:
        raise Unclear(plant.problem or "The plant timezone is not recorded.")
    return plant.zone


def _now(plant: Plant) -> datetime:
    if plant.now is None:
        raise Unclear(plant.problem or "Without a clock nobody can say when that was.")
    return plant.now


def _at(day: date, clock: int, plant: Plant) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=_zone(plant)) + timedelta(minutes=clock)


def _dated(value: Any, plant: Plant, before: date | None = None, after: date | None = None) -> date:
    """A day the request names. A missing year is taken from the other end of the range, or from the clock."""
    if isinstance(value, int):
        _zone(plant)
        return _now(plant).date() + timedelta(days=value)
    weekday, day, month, year = value
    if year is None:
        if after:
            year = after.year + ((month, day) < (after.month, after.day))
        elif before:
            year = before.year - ((month, day) > (before.month, before.day))
        elif plant.now is None:
            raise Unclear("The year is not stated.")
        else:
            today = plant.now.date()
            year = today.year - ((month, day) > (today.month, today.day))
            if (today - date(year, month, day)).days > 183:    # "20 July" asked on 14 July: last year, or a slip?
                raise Unclear("The year is not stated, and that day has not come round yet this year.")
    found = date(year, month, day)
    if weekday and f"{found:%A}".lower()[:3] != weekday.lower()[:3]:
        raise Unclear(f"{found:%d %B %Y} was a {found:%A}, not a {weekday.capitalize()}.")
    return found


def _range(start: datetime, end: datetime, plant: Plant, basis: str) -> Window:
    now = plant.now
    if end <= start:
        raise Unclear("That window ends before it starts.")
    if now and start > now:
        raise Unclear("That window lies in the future.")
    return Window(start, end, basis=basis, now=now)


def shift_window(plant: Plant, name: str, day: date) -> Window:
    """The shift that starts on the given plant-local day. A night shift ends on the next one."""
    if name not in plant.shifts:
        raise Unclear(f"The {name} shift is not in the shift calendar.")
    begin, finish = plant.shifts[name]
    return Window(_at(day, begin, plant), _at(day, finish if finish > begin else finish + MIDNIGHT, plant), now=plant.now,
                  basis=f"{name} shift {begin // 60:02}:{begin % 60:02} to {finish // 60:02}:{finish % 60:02}, starting {day:%d %b %Y}")


def _shift(when: str, name: str, day: Any, plant: Plant) -> Window:
    if name and name not in plant.shifts:
        raise Unclear(f"The {name} shift is not in the shift calendar.")
    if when in ("every", "each", "all", "both", "any", "next", "same"):
        raise Unclear(f"'{when} shift' does not name one shift.")
    if day is not None:
        if when or not name:
            raise Unclear("The request names a day and a relative shift.")
        found = shift_window(plant, name, _dated(day, plant))
        return _range(found.start, found.end, plant, found.basis)
    length = sum((b - a) % MIDNIGHT or MIDNIGHT for a, b in plant.shifts.values())
    if not name and length != MIDNIGHT:
        raise Unclear("The shift calendar does not cover the whole day.")
    now = _now(plant)
    runs = sorted((shift_window(plant, n, now.date() + timedelta(days=back)) for n in ([name] if name else plant.shifts) for back in range(-2, 2)), key=lambda w: w.start)
    running = next((w for w in runs if w.start <= now < w.end), None)
    finished = [w for w in runs if w.end <= now]
    if when in ("this", "current", "ongoing", "running"):
        if running is None:
            raise Unclear(f"No {name} shift is running at {now:%H:%M}.")
        return running
    if running and (when in ("", "latest", "most recent") or when == "last night" and running.start.date() < now.date()):
        raise Unclear(f"The {name or 'current'} shift is still running. It could mean this one or the one before.")
    return finished[-1]


def _build(pattern: str, values: list[Any], plant: Plant) -> Window:
    kinds = re.sub(r"[fs-]", "", pattern)
    if pattern == "D":
        day = _dated(values[0], plant)
        return _range(_at(day, 0, plant), _at(day, MIDNIGHT, plant), plant, f"plant-local day {day:%d %b %Y}")
    if pattern in ("E", "fE"):
        first, last, month, year = values[0]
        end = _dated((None, last, month, year), plant)
        return _range(_at(end.replace(day=first), 0, plant), _at(end, MIDNIGHT, plant), plant, "both days included")
    if pattern in ("S", "DS", "SD"):
        when, name = values[kinds.index("S")]
        return _shift(when, name, values[kinds.index("D")] if "D" in kinds else None, plant)
    if pattern == "N":
        count, unit = values[0]
        now, span = _now(plant), _span(count, unit)
        if not span:
            raise Unclear("That window is empty.")
        return Window((now.astimezone(UTC) - span).astimezone(now.tzinfo), now, basis=f"the last {count:g} {unit} before the clock", now=now)
    if pattern == "P":
        which, unit = values[0]
        _zone(plant)
        today = _now(plant).date()
        first = today - timedelta(days=today.weekday()) if unit == "week" else today.replace(day=1)
        if which == "this":
            return Window(_at(first, 0, plant), plant.now, basis=f"this calendar {unit}, plant time", now=plant.now)
        before = first - timedelta(days=7) if unit == "week" else (first - timedelta(days=1)).replace(day=1)
        return Window(_at(before, 0, plant), _at(first, 0, plant), basis=f"last calendar {unit}, plant time", now=plant.now)
    if re.fullmatch(r"f?T-T", pattern):
        raise Unclear("The times are given without a date.")
    if re.fullmatch(r"f?T-TD|Df?T-T|f?DT-T", pattern):
        day = _dated(values[kinds.index("D")], plant)
        first, last = (v for v, kind in zip(values, kinds, strict=True) if kind == "T")
        if last <= first:
            raise Unclear("The times cross midnight, so it is not clear which day they start on.")
        return _range(_at(day, first, plant), _at(day, last, plant), plant, "explicit times")
    if re.fullmatch(r"sT", pattern):
        now = _now(plant)
        return _range(_at(now.date(), values[0], plant), now, plant, "from then until the clock")
    if m := re.fullmatch(r"(?:s(D|DT|TD|I)|f?(D|DT|TD|I)W)", pattern):
        start = _moment(m[1] or m[2], values, plant, first=True)
        return _range(start, _now(plant), plant, "from then until the clock")
    if m := re.fullmatch(r"f?(D|DT|TD|I)-(D|DT|TD|I)", pattern):
        one, two = values[:len(m[1])], values[len(m[1]):]
        year_given = "D" in m[1] and "D" in m[2] and not isinstance(one[m[1].index("D")], int) and one[m[1].index("D")][3] is not None
        if year_given:       # "from 30 December 2026 to 2 January"
            start = _moment(m[1], one, plant, first=True)
            end = _moment(m[2], two, plant, first=False, after=_dated(one[m[1].index("D")], plant))
        else:                # "from 30 December to 2 January 2027"
            end = _moment(m[2], two, plant, first=False)
            start = _moment(m[1], one, plant, first=True, before=_dated(two[m[2].index("D")], plant) if "D" in m[2] else None)
        return _range(start, end, plant, "explicit start and end")
    raise Unclear("The request does not give one clear start and end.")


def _moment(kinds: str, values: list[Any], plant: Plant, first: bool, before: date | None = None, after: date | None = None) -> datetime:
    """A day on its own starts at midnight, and as the end of a range it counts in full."""
    if kinds == "I":
        return values[0]
    day = _dated(values[kinds.index("D")], plant, before, after)
    return _at(day, values[kinds.index("T")] if "T" in kinds else 0 if first else MIDNIGHT, plant)
