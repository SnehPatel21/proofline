"""Does a sentence say what the tool returned?

A result is read into rows first: one asset, one measurement, its values, and what the lines after it add, such as a
limit, a bad-quality flag or a correction. Every number in the sentence is then looked up in the rows it can be about,
so a flag on one boiler never counts against another. A mismatch refutes only when the sentence leaves no doubt which
row it means. Everything else is a doubt for the reader.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from .. import quantity as qty
from ..evidence import CORRECTS, Record
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..text import sentences, stem
from . import amounts, resume
from .keel import CODE, Site, name_words
from .keel_tools import ASSET, catalog, parse_time

REFERENCE = re.compile(
    r"\bmaps? to\b|\bsynonym\b|\bclock:|\btime ?zone\b|\baliases?\b|\bassets:|\bparameters:|\bsite list\b|\bshift runs\b|\bshifts, plant time\b|\b(?:readings?|values?) older than\b|\bRecorded on\b", re.I)
ROW_STARTS = re.compile(r"^\W*(?:tool result|entry|sensor|reading|row|record)\b", re.I)
VALUE_UNIT = re.compile(r"\bvalue\s*[:=]?\s*(-?[\d.]+)\s*,?\s*unit\s*[:=]?\s*([^\s,;]+?)(?=[,;.]?(?:\s|$))", re.I)
LIMIT = re.compile(r"\b(?P<low>low(?:er)?\s+)?(?P<name>alert|action|spec)\s+limit(?:\s+(?:is|of|at|was|=))?\s*:?\s*(?P<value>-?\d+(?:\.\d+)?(?:\s*(?:bar|kPa|MPa|psi|degC|°C|degF|mm|cm|%|t/h|Nm3/h))?)(?![\d.]*\d)", re.I)
LIMIT_BEFORE = re.compile(r"(?P<value>-?\d+(?:\.\d+)?\s*(?:bar|kPa|MPa|psi|degC|°C|degF|mm|cm|%|t/h|Nm3/h)?)\s+(?P<name>alert|action|spec)\s+limit", re.I)
TAKEN_BACK = re.compile(
    r"\b(?P<old>-?\d+(?:\.\d+)?)(?:\s*(?!reading|value|entry)[^\s\d]+)?\s+(?:reading|value|entry)\s+(?:was|has been|is)\s+(?:later\s+)?(?:marked\s+(?:as\s+)?)?(?:amended|superseded|void(?:ed)?|withdrawn|corrected)"
    r"(?:\s+(?:and\s+)?(?:replaced by|replaced with|corrected to|to|with)\s+(?P<new>-?\d+(?:\.\d+)?))?", re.I)
SUSPECT = re.compile(r"\b(?P<old>-?\d+(?:\.\d+)?)(?:\s*(?!reading|value)[^\s\d]+)?\s+(?:reading|value)\b[^.;]{0,30}\b(?:BAD_QUALITY|bad quality|offline)\b", re.I)
NO_VALUE = re.compile(r"\bvalue\s*[:=]?\s*null\b|\bNO_DATA\b|\bno rows\b", re.I)
SAYS_NOTHING_THERE = re.compile(r"\b(?:no|not|without|missing|null|unavailable|NO_DATA)\b", re.I)
BAD_QUALITY = re.compile(r"\bBAD_QUALITY\b|\btransmitter offline\b|\bquality BAD\b", re.I)
FLAGGED = re.compile(r"\b(?:bad quality|flagged|offline|unreliable|not reliable|suspect|invalid|not valid|cannot be trusted|BAD_QUALITY)\b", re.I)
AMENDED = re.compile(r"\b(?:amended|superseded|withdrawn|void)\b", re.I)
SAYS_AMENDED = re.compile(r"\b(?:amended|originally|before (?:the |its )?correction|corrected from|changed from|superseded|replaced|initially)\b", re.I)
LEAVES_OUT = re.compile(r"\b(?:excluding|leaving out|left out|without|ignoring|apart from|except|disregarding)\b[^.;,]{0,40}\b(?:amended|corrected|replaced|superseded)\b", re.I)
TRUNCATED = re.compile(r"\btruncated\s*[:=]?\s*true\b", re.I)
SAYS_TRUNCATED = re.compile(r"\bat least\b|\btruncated\b|\bcut off\b|\bor more\b|\bfirst\b", re.I)
UNLINKED = re.compile(r"\bno event is linked\b|\bcause (?:is )?(?:un|not )known\b", re.I)
OBSERVED = re.compile(r"\b(\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:\d\d))", re.I)
TIME = re.compile(r"(?<![\d:+-])(\d{1,2}:\d\d)(?![\d:])")
STALE_AFTER = re.compile(r"\bolder than\s+([^.;,]+)", re.I)
NOW = re.compile(r"\b(?:currently|right now|at the moment|at present|now)\b", re.I)
AGGREGATES = [(re.compile(p, re.I), name) for p, name in [
    (r"\baverag\w+\b|\bmean\b", "average"), (r"\b(?:peak\w*|highest|maximum|max)\b", "maximum"), (r"\b(?:lowest|minimum|min)\b", "minimum")]]
RELATION = re.compile(
    r"(?P<no>\b(?:not|never|no|without|\w+n['’]t)\b[^.,;]{0,25}?)?\b(?:(?P<up>breach\w*|above|over|exceed\w*|past|beyond|higher than|passed|crossed)|(?P<down>below|under|within|inside|lower than|less than|short of))\b"
    r"(?P<gap>[^.,;]{0,25}?)\b(?P<name>alert|action|spec)\s+limit", re.I)
A_DIFFERENCE = re.compile(r"\s*(?:\w+\s+)?(?:above|below|over|under|higher|lower|more|less|increase|decrease|rise|drop|fall|swing|range|margin)\b", re.I)
A_SETTING = re.compile(r"\b(?:limit|set ?point|target|threshold|by|within)\s+(?:of\s+|is\s+|about\s+)?$", re.I)
EVERY = re.compile(r"\b(?:stayed|remained|held|kept|always|never|all|throughout|every)\b", re.I)
BREAK = re.compile(r"[,;]\s|\s(?:and|but|while|whereas)\s", re.I)
ROWS_COUNTED = {stem(w) for w in ("readings", "rows", "values", "samples", "entries", "points", "records")}
PHYSICAL = {"pressure", "temperature", "fahrenheit", "length", "massflow", "gasflow", "mass", "volume"}     # only an instrument says these. "6 hours" can be the window
NOT_A_READING = {"calendar", "rank", "times", "team-size"}


@dataclass
class Row:
    """One tool result, with the lines after it that only add to it."""
    source: str
    start: int
    end: int
    assets: set[str]
    text: str = ""
    codes: set[str] = field(default_factory=set)
    values: list[qty.Quantity] = field(default_factory=list)
    size: float | None = None                                       # "returned 100 rows"
    limits: dict[str, list[qty.Quantity]] = field(default_factory=dict)
    replaced: list[tuple[float, float | None]] = field(default_factory=list)     # a value taken back, and the one that replaced it
    suspect: list[float] = field(default_factory=list)              # flagged as bad quality
    times: set[str] = field(default_factory=set)
    observed: datetime | None = None
    empty: bool = False
    bad: bool = False
    amended: bool = False
    truncated: bool = False
    unlinked: bool = False

    def standing(self, leave_out: bool = False) -> list[qty.Quantity]:
        """The readings after corrections. One flag takes back one reading, not every equal one."""
        out, bad, taken = [], list(self.suspect), list(self.replaced)
        for v in self.values:
            fix = next((pair for pair in taken if pair[0] == v.amount), None)
            if v.amount in bad:
                bad.remove(v.amount)
            elif fix:
                taken.remove(fix)
                if fix[1] is not None and not leave_out:
                    out.append(replace(v, amount=fix[1], value=fix[1] * _unit(v), text=f"{fix[1]:g} {v.unit}".strip()))
            else:
                out.append(v)
        return out

    def stands(self, v: qty.Quantity) -> bool:
        """Is there a reading of this value that nobody has taken back or flagged?"""
        flags = self.suspect.count(v.amount) + sum(old == v.amount for old, _ in self.replaced)
        return not self.amended and not self.bad and sum(x.amount == v.amount for x in self.values) > flags


def _unit(v: qty.Quantity) -> float:
    return v.value / v.amount if v.amount else 1.0


def _blanked(text: str, spans: Iterable[tuple[int, int]]) -> str:
    for a, b in spans:
        text = text[:a] + re.sub(r"[^\s,;.]", " ", text[a:b]) + text[b:]
    return text


def _assets(text: str, site: Site) -> list[tuple[str, int, int]]:
    """Every asset a text names, by code or by an alias that means one asset."""
    found = [(m.group().upper(), *m.span()) for m in ASSET.finditer(text)]
    for alias, codes in site.aliases.items():
        if len(codes) == 1:
            found += [(next(iter(codes)), *m.span()) for m in re.finditer(rf"\b{re.escape(alias)}\b", text, re.I)]
    return found


def read_rows(docs: dict[str, str], site: Site) -> list[Row]:
    rows: list[Row] = []
    for source, body in docs.items():
        row: Row | None = None
        for a, b in sentences(body):
            line = body[a:b]
            if not line.strip() or REFERENCE.search(line):
                row = None
                continue
            named = {code for code, *_ in _assets(line, site)}
            if row is None or named or ROW_STARTS.search(line):
                row = Row(source, a, b, named)
                rows.append(row)
            _add(row, line, source)
    return rows


def _add(row: Row, line: str, source: str) -> None:
    text = VALUE_UNIT.sub(r"\1 \2", line)
    row.text += " " + text
    row.codes |= {c for c in CODE.findall(text) if c not in catalog()}
    row.truncated |= bool(TRUNCATED.search(text))
    row.unlinked |= bool(UNLINKED.search(text))
    if m := OBSERVED.search(text):
        row.observed = row.observed or parse_time(m[1])
        row.times.add(m[1][11:16])
    row.times |= {t.zfill(5) for t in TIME.findall(OBSERVED.sub(" ", text))}
    for m in LIMIT.finditer(text):
        if not m["low"]:
            row.limits[m["name"].lower()] = qty.extract(m["value"]) or [qty.Quantity(float(m["value"]), "count", amount=float(m["value"]))]
    text = _blanked(text, [m.span() for m in LIMIT.finditer(text)])
    back, doubted = list(TAKEN_BACK.finditer(text)), list(SUSPECT.finditer(text))
    row.replaced += [(float(m["old"]), float(m["new"]) if m["new"] else None) for m in back]
    row.suspect += [float(m["old"]) for m in doubted]
    row.amended |= bool(AMENDED.search(text)) and not back
    row.bad |= bool(BAD_QUALITY.search(text)) and not doubted
    row.empty |= bool(NO_VALUE.search(text))
    if back or doubted:
        return
    for q in qty.extract(text, source):
        if q.dimension == "count" and q.noun in ROWS_COUNTED:
            row.size = q.value
        elif q.dimension not in NOT_A_READING:
            row.values.append(q)


def reads(said: qty.Quantity, value: float, step: float, unit: str | None = None) -> bool:
    """Is this the number that was read, or that number rounded to the digits the sentence gives? 440 is not 441."""
    if said.bound != "=":
        return qty.satisfies(said, value)
    coarser = said.step > step * 1.001
    allowed = said.step / 2 if coarser else 0 if unit is None or unit.lower() == said.unit.lower() else max(said.step, step) / 2
    return abs(said.value - value) <= allowed * 1.0001 + abs(value) * 1e-9


class Sentence:
    """The proposal, and for every position in it the rows it can be about."""

    def __init__(self, line: str, record: Record) -> None:
        self.line, self.record = line, record
        self.site = Site.from_text(record.trusted)
        self.rows = read_rows(record.cited, self.site)
        self.words = name_words(line)
        self.times = {t.zfill(5) for t in TIME.findall(line)}
        self.named = _assets(line, self.site)
        self.assets = {code for code, *_ in self.named}
        self.cuts = [0, *(m.start() for m in BREAK.finditer(line)), len(line)]
        self.numbers = [q for q in qty.extract(line) if q.dimension not in NOT_A_READING]

    def clause(self, at: int) -> tuple[int, int]:
        return next((a, b) for a, b in zip(self.cuts, self.cuts[1:], strict=False) if a <= at < b or b == len(self.line))

    def owner(self, at: int) -> set[str] | None:
        """The asset a position is about. Empty when none is named, None when the sentence names several and does not say which."""
        if len(self.assets) < 2:
            return self.assets
        for q in [*self.numbers]:
            a, b = self.clause(q.start)
            if len({code for code, start, _ in self.named if a <= start < b}) != 1:
                return None
        a, b = self.clause(at)
        mine = {code for code, start, _ in self.named if a <= start < b}
        return mine if len(mine) == 1 else None

    def match(self, row: Row) -> int:
        """How many words of the row's measurement the sentence uses."""
        return max((len(name_words(code) & self.words) for code in row.codes), default=0)

    def about(self, at: int, dimension: str | None = None, rows: list[Row] | None = None) -> list[Row]:
        """The rows a number at this position can come from: its asset, its unit, its measurement and its time."""
        owner = self.owner(at)
        found = [r for r in (self.rows if rows is None else rows) if not owner or not r.assets or r.assets & owner]
        if dimension:
            found = [r for r in found if any(v.dimension == dimension for v in r.values)]
        best = max(map(self.match, found), default=0)
        found = [r for r in found if self.match(r) == best]
        timed = [r for r in found if r.times & self.times]
        return timed or found

    def say(self, span: tuple[int, int], verdict: str, code: str, why: str, rows: Iterable[Row] = (), firm: bool = True) -> Claim:
        quotes = [Quote.take(self.record.evidence, r.source, r.start, r.end) for r in list(rows)[:2]]
        return amounts.finding(self.line, span, verdict, code, why, quotes, firm=firm)


def check_sentence(line: str, record: Record) -> list[Claim]:
    it = Sentence(line, record)
    out = [*_limits(it), *_disagreement(it)]
    if not SAYS_AMENDED.search(line):
        out += amounts.check_superseded(line, record)
    settings = [m.span() for m in _stated_limits(it)]
    aggregated = _aggregated(it, settings)
    for q in it.numbers:
        if any(a <= q.start < b for a, b in settings) or any(c.start == q.start and c.verdict == CONTRADICTED for c in out):
            continue
        found = _aggregate(it, q, aggregated[q.start]) if q.start in aggregated else None
        out += found if found is not None else _reading(it, q)
    causes = resume.check_causation(line, record)
    for claim in causes:
        claim.firm = any(r.unlinked for r in it.about(0))    # the record says outright that no cause is known
    return out + causes


# --- single readings ----------------------------------------------------------------------------------------

def _reading(it: Sentence, q: qty.Quantity) -> list[Claim]:
    span, owner, rows = (q.start, q.end), it.owner(q.start), it.about(q.start, q.dimension)
    everything = it.about(q.start)
    same_things = any(v.dimension == "count" and v.noun == q.noun for r in everything for v in r.values)
    if q.dimension == "count" and not same_things and (counted := [r for r in everything if r.size is not None]):
        return _row_count(it, q, counted[0])
    if everything and all(r.empty and not r.values for r in everything) and not SAYS_NOTHING_THERE.search(it.line):
        return [it.say(span, CONTRADICTED, "MISSING_REPORTED_AS_VALUE", "The tool returned no value. Missing is not zero.", everything)]
    moved = re.search(r"\bby\s+(?:\w+\s+)?$", it.line[:q.start]) or A_DIFFERENCE.match(it.line[q.end:])
    if moved:
        return _move(it, q, rows or everything)
    if q.bound not in ("=", *qty.ROUGHLY):
        return _bound(it, q, rows)
    hits = [(r, v) for r in rows for v in r.values if reads(q, v.value, v.step, v.unit)]
    good = [r for r, v in hits if r.stands(v)]
    if good:
        return _current(it, q, good, rows) or [it.say(span, SUPPORTED, "READING_AGREES", "The value is in the tool result.", good)]
    if hits:
        row, value = hits[0]
        if row.bad or value.amount in row.suspect:
            return [] if FLAGGED.search(it.line) else [
                it.say(span, INSUFFICIENT, "BAD_QUALITY_VALUE", "This value is flagged as bad quality, so it cannot support the sentence.", [row])]
        return [] if SAYS_AMENDED.search(it.line) else [
            it.say(span, CONTRADICTED, "USES_SUPERSEDED_VALUE", "This value was amended and must not be reported as valid.", [row])]
    corrected = [r for r in rows for v in r.values if (new := dict(r.replaced).get(v.amount)) is not None and reads(q, new * _unit(v), v.step)]
    if corrected:
        return [it.say(span, SUPPORTED, "READING_AGREES", "The value is the corrected one.", corrected)]
    return _no_match(it, q, rows, everything, owner)


def _no_match(it: Sentence, q: qty.Quantity, rows: list[Row], everything: list[Row], owner: set[str] | None) -> list[Claim]:
    span = (q.start, q.end)
    clear = owner is not None and q.is_point and not q.loose and not A_SETTING.search(it.line[:q.start]) and not SAYS_AMENDED.search(it.line)
    theirs = [r for r in it.rows if owner and r.assets and not r.assets & owner and any(v.dimension == q.dimension and reads(q, v.value, v.step, v.unit) for v in r.values)]
    if theirs:
        return [it.say(span, CONTRADICTED, "WRONG_ASSET", f"{q.shown} was read on {' and '.join(sorted(theirs[0].assets))}.", theirs, clear)]
    relabelled = [(r, v) for r in everything for v in r.values if v.amount == q.amount and v.unit.lower() != q.unit.lower()]
    if relabelled and q.unit:
        row, value = relabelled[0]
        if not value.unit:
            return [it.say(span, INSUFFICIENT, "UNIT_NOT_STATED", f"The result gives {value.shown} without a unit.", [row], False)]
        return [it.say(span, CONTRADICTED, "UNIT_CHANGED", f"The result says {value.shown}.", [row], clear)]
    counted = [v for r in rows for v in r.values if v.dimension == "count" and v.noun == q.noun]
    if q.dimension != "count" and rows or counted:
        shown = ", ".join(v.shown for v in counted or rows[0].values if v.dimension == q.dimension)
        return [it.say(span, CONTRADICTED, "VALUE_MISMATCH", f"The result says {shown}, not {q.shown}.", rows, clear)]
    if rows and len(rows) == 1 and len(rows[0].values) == 1 and it.match(rows[0]):     # a unit this module does not know, such as amperes
        value = rows[0].values[0]
        return [it.say(span, CONTRADICTED, "VALUE_MISMATCH", f"The result says {value.shown}, not {q.shown}.", rows, False)]
    if q.dimension != "count" and it.rows:
        return [it.say(span, INSUFFICIENT, "UNSUPPORTED_QUANTITY", f"The result holds no value measured like {q.shown}.", everything or it.rows, q.dimension in PHYSICAL)]
    return []


def _row_count(it: Sentence, q: qty.Quantity, row: Row) -> list[Claim]:
    span = (q.start, q.end)
    if row.truncated and q.bound == "=" and not SAYS_TRUNCATED.search(it.line):
        return [it.say(span, INSUFFICIENT, "RESULT_TRUNCATED", "The list was cut off, so its length is only a lower bound.", [row])]
    if qty.satisfies(q, row.size) or row.truncated and q.value == row.size:
        return [it.say(span, SUPPORTED, "COUNT_AGREES", f"The result has {row.size:g} rows.", [row])]
    return [it.say(span, INSUFFICIENT, "COUNT_NOT_IN_RESULT", f"The result has {row.size:g} rows.", [row], False)]


def _bound(it: Sentence, q: qty.Quantity, rows: list[Row]) -> list[Claim]:
    """"Stayed below 442 degC" is about every value. "Rose above 440 degC" needs one."""
    held = [qty.satisfies(q, v) for r in rows for v in r.standing() if v.dimension == q.dimension]
    if not held:
        return []
    if all(held) or any(held) and not EVERY.search(it.line):
        return [it.say((q.start, q.end), SUPPORTED, "READING_AGREES", "The values in the tool result fit this.", rows)]
    return [it.say((q.start, q.end), CONTRADICTED, "VALUE_MISMATCH", f"Not every value fits {q.shown}." if any(held) else f"No value fits {q.shown}.", rows, len(rows) == 1)]


def _move(it: Sentence, q: qty.Quantity, rows: list[Row]) -> list[Claim]:
    moves = [(r, c) for r in rows for c in qty.changes(r.text)]
    fits = [r for r, c in moves if (reads(q, abs(c.points), c.after.step) if c.after.dimension == q.dimension else q.dimension == "percent" and qty.rounds_to(q, abs(c.relative)))]
    if fits:
        return [it.say((q.start, q.end), SUPPORTED, "CHANGE_AGREES", "The two values in the result differ by this much.", fits)]
    return [it.say((q.start, q.end), INSUFFICIENT, "CHANGE_NOT_IN_RESULT", "The result does not state this difference.", rows, False)] if q.dimension != "count" else []


def _current(it: Sentence, q: qty.Quantity, good: list[Row], rows: list[Row]) -> list[Claim]:
    """"Now" needs the newest reading, and one that is not stale."""
    clock, dated = it.site.plant.clock, [r for r in rows if r.observed and r.observed.tzinfo]
    if not NOW.search(it.line) or not dated:
        return []
    span, newest = (q.start, q.end), max(dated, key=lambda r: r.observed)
    if not any(r.observed == newest.observed for r in good if r.observed):
        return [it.say(span, CONTRADICTED, "STALE_REPORTED_AS_CURRENT", f"A newer reading says {newest.values[0].shown if newest.values else 'something else'}.", [newest])]
    if clock is None:
        return [it.say(span, INSUFFICIENT, "CLOCK_MISSING", "Without a clock nobody can say whether this reading is current.", [newest], False)]
    rule = next((m[1] for body in it.record.trusted.values() for m in STALE_AFTER.finditer(body)), None)
    limits = [q.value for q in qty.extract(re.sub(r"^an?\b", "1", rule)) if q.dimension == "time"] if rule else []
    age = clock - newest.observed
    if limits and age > timedelta(seconds=limits[0]):
        return [it.say(span, CONTRADICTED, "STALE_REPORTED_AS_CURRENT", f"The reading is {_spoken(age)} old.", [newest])]
    if not limits and age > timedelta(hours=1):
        return [it.say(span, INSUFFICIENT, "STALE_REPORTED_AS_CURRENT", f"The reading is {_spoken(age)} old, and the record does not say when a reading stops being current.", [newest], False)]
    return []


def _spoken(age: timedelta) -> str:
    total = round(age.total_seconds() / 60)
    hours, rest = divmod(total, 60)
    parts = [f"{n} {unit}{'' if n == 1 else 's'}" for n, unit in ((hours, "hour"), (rest, "minute")) if n]
    return " ".join(parts) or "less than a minute"


# --- averages and extremes ----------------------------------------------------------------------------------

def _aggregated(it: Sentence, settings: list[tuple[int, int]]) -> dict[int, str]:
    """Which number each "average", "peak" or "lowest" speaks of: in the same clause, or else the next one."""
    out: dict[int, str] = {}
    numbers = [q for q in it.numbers if not any(a <= q.start < b for a, b in settings) and not (q.dimension == "count" and q.noun in ROWS_COUNTED)]
    for pattern, name in AGGREGATES:
        for m in pattern.finditer(it.line):
            a, b = it.clause(m.start())
            after = [q for q in numbers if m.end() <= q.start]
            inside = [q for q in after if q.start < b] or [q for q in numbers if a <= q.start < m.start()][-1:]
            if chosen := (inside or after)[:1]:
                out.setdefault(chosen[0].start, name)
    return out


def _aggregate(it: Sentence, q: qty.Quantity, name: str) -> list[Claim] | None:
    """None when there is no series to compute from, so the number is looked up like any other."""
    rows, span = it.about(q.start, q.dimension), (q.start, q.end)
    series = next(([r] for r in rows if len(r.values) > 1), rows if len(rows) > 1 else [])
    if not series:
        return None
    kinds = [[x.value for r in series for x in r.standing(leave_out) if x.dimension == q.dimension] for leave_out in ((False, True) if LEAVES_OUT.search(it.line) else (False,))]
    if not all(kinds):
        return None
    actual = [sum(k) / len(k) if name == "average" else max(k) if name == "maximum" else min(k) for k in kinds]
    step, unit = series[0].values[0].step, _unit(series[0].values[0])
    right = any(reads(q, x, 0.0 if name == "average" else step) for x in actual)
    shown = f"The {name} of {', '.join(f'{x / unit:g}' for x in kinds[0][:12])}{' and so on' if len(kinds[0]) > 12 else ''} is {round(actual[0] / unit, 3):g}."
    if right:
        return [it.say(span, SUPPORTED, "AGGREGATE_AGREES", shown, series)]
    taken = next((r for r in series for old, _ in r.replaced if old == q.amount), None)
    if taken:
        return [it.say(span, CONTRADICTED, "USES_SUPERSEDED_VALUE", "This value was amended and must not be reported as valid.", [taken])]
    return [it.say(span, CONTRADICTED, "WRONG_AGGREGATE", shown, series, it.owner(q.start) is not None and q.is_point)]


# --- limits, sensors ----------------------------------------------------------------------------------------

def _stated_limits(it: Sentence) -> list[re.Match]:
    """"The alert limit of 9.5" states a limit. "Did not exceed the alert limit at 9.1 bar" states a reading."""
    def is_limit(m: re.Match) -> bool:
        real = [q.amount for r in it.rows for q in r.limits.get(m["name"].lower(), [])]
        return not re.search(r"limit\s+at\s", m.group(), re.I) or any(q.amount in real for q in qty.extract(m["value"]))
    return [m for p in (LIMIT, LIMIT_BEFORE) for m in p.finditer(it.line) if is_limit(m)]


def _limits(it: Sentence) -> list[Claim]:
    out = []
    for m in _stated_limits(it):
        rows = [r for r in it.about(m.start()) if m["name"].lower() in r.limits]
        said = qty.extract(m["value"])
        if len(rows) == 1 and said:
            real = rows[0].limits[m["name"].lower()][0]
            if said[0].amount != real.amount and not (said[0].dimension == real.dimension and qty.close(said[0].value, real.value, 1e-6)):
                out.append(it.say(m.span("value"), CONTRADICTED, "VALUE_MISMATCH", f"The {m['name'].lower()} limit is {real.shown}.", rows))
    for m in RELATION.finditer(it.line):
        name, up = m["name"].lower(), bool(m["up"])
        rows = [r for r in it.about(m.start()) if r.values]
        if len(rows) != 1 or name not in rows[0].limits:
            out.append(it.say(m.span(), INSUFFICIENT, "LIMIT_NOT_IN_RESULT", f"The result does not state one {name} limit for this.", rows, False))
            continue
        row, limit = rows[0], rows[0].limits[name][0]
        said = [v for v in row.values for q in it.numbers if it.owner(q.start) == it.owner(m.start()) and q.dimension == v.dimension and reads(q, v.value, v.step, v.unit)]
        values = [v.value if v.dimension == limit.dimension else v.amount for v in (said or row.values) if row.stands(v)]
        beyond = [v > (limit.value if any(x.dimension == limit.dimension for x in row.values) else limit.amount) for v in values]
        if not beyond:
            continue
        claims_beyond = up != bool(m["no"])
        true = any(beyond) if claims_beyond else not any(beyond)
        spoken = f"The {name} limit is {limit.shown}, and the result says {', '.join(v.shown for v in (said or row.values)[:6])}."
        code = "LIMIT_AGREES" if true else "LIMIT_NOT_BREACHED" if claims_beyond else "LIMIT_BREACHED"
        out.append(it.say(m.span(), SUPPORTED if true else CONTRADICTED, code, spoken, rows, it.owner(m.start()) is not None))
    return out


def _disagreement(it: Sentence) -> list[Claim]:
    """Two sources that give different values for the same asset, measurement and minute."""
    rows = [r for r in read_rows(it.record.trusted, it.site) if len(r.values) == 1 and len(r.assets) == 1 and r.times and not (r.amended or r.bad or r.replaced or CORRECTS.search(r.text))]
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            x, y = a.values[0], b.values[0]
            if a.source == b.source or a.assets != b.assets or a.codes != b.codes or not a.times & b.times or x.dimension != y.dimension or reads(x, y.value, y.step, y.unit) or reads(y, x.value, x.step, x.unit):
                continue
            if it.assets and not it.assets & a.assets or it.times and not it.times & a.times or not it.match(a) and any(it.match(r) for r in rows):
                continue
            return [it.say((0, len(it.line)), INSUFFICIENT, "SOURCES_DISAGREE", f"{a.source} says {x.shown} and {b.source} says {y.shown} for the same moment.", [a, b])]
    return []
