"""Numbers, units and dates in a résumé line: the part of a claim that code can settle without a language model.

A check here may refute a line, and nobody can overrule that. So three things have to hold first: both numbers were read
with confidence, they measure the same thing, and no simple sum leads from one to the other. When any of them is open,
the check raises a doubt and a reader decides.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from .. import bounds
from .. import quantity as qty
from ..dates import MONTHS, WEEKDAY, Interval, gap_months, intervals, months_named, starts, union_months
from ..evidence import Record
from ..facts import number, show, told, with_unit
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..text import clause_around, concept, content, sentence_at, sentences, stem, tokens

LOOSELY = qty.LOOSELY


# --- what a check hands back ---------------------------------------------------------------------------------

def finding(line: str, span: tuple[int, int], verdict: str, code: str, why: str, quotes: Iterable[Quote] = (), firm: bool = True) -> Claim:
    return Claim(line[slice(*span)], verdict, code, why, list(quotes), *span, firm=firm)


def number_in(line: str, q: qty.Quantity) -> tuple[int, int]:
    """What a finding about a number is marked on: the number and what it counts. The check compared nothing else in the line."""
    if q.dimension == "count" and not q.guessed:
        for word in list(re.finditer(r"[^\W\d_][\w'’-]*", line[q.end:]))[:5]:
            if stem(word.group()) == q.noun:
                return q.start, q.end + word.end()
    return q.start, q.end


def quote_at(record: Record, source: str, at: int) -> list[Quote]:
    place = sentence_at(sentences(record.evidence[source]), at)
    return [Quote.take(record.evidence, source, *place)] if place else []


# --- what a sentence is about --------------------------------------------------------------------------------

GENERIC = {concept(w) for w in """total amount rate level size value figure result work job role percent point part half double triple more less few most least average high low last good great
    person thing way use get give go come keep reach reduce increase improve fast quick slow halve change shorter longer number""".split()} | {concept(u) for u in [*qty.UNITS, *qty.SMALL, *qty.TENS, *qty.SCALE] if u.isalpha()}  # noqa: SIM905


def topic(text: str) -> set[str]:
    """The content words of a sentence, without numbers, units and the words that would fit any sentence."""
    return content(text) - GENERIC


def passage(body: str, at: int, spans: list[tuple[int, int]] | None = None) -> str:
    """The sentence around a position. "It now takes 5 minutes" says nothing without the sentence before it."""
    spans = sentences(body) if spans is None else spans
    place = sentence_at(spans, at)
    if place is None:
        return body
    first = i = spans.index(place)
    while first > 0 and re.match(r"(?:It|They|This|That|These|Those|He|She|Each|Both|There|The (?:new|old) one)\b", body[slice(*spans[first])]):
        first -= 1
    return body[spans[first][0]:spans[i][1]]


class Figures:
    """Every number, change and period in a set of documents, read once."""

    def __init__(self, docs: dict[str, str]) -> None:
        self.docs = docs
        self.direct = [q for source, body in docs.items() for q in qty.extract(body, source)]
        self.derived = [d for source, body in docs.items() for d in qty.derived([q for q in self.direct if q.source == source], body, source)]
        self.derived += qty.totals(self.direct)
        self.moves = [m for source, body in docs.items() for m in qty.changes(body, source)]
        self.periods = [p for source, body in docs.items() for p in intervals(body, source)]
        self._spans = {source: sentences(body) for source, body in docs.items()}
        self._topics: dict[tuple[str, int], set[str]] = {}
        self._same: dict[tuple[str, str], tuple[bool, bool]] = {}

    def passage(self, source: str, at: int) -> str:
        return passage(self.docs[source], at, self._spans[source])

    def topic(self, source: str, at: int) -> set[str]:
        if (source, at) not in self._topics:
            self._topics[source, at] = topic(self.passage(source, at))
        return self._topics[source, at]

    def same_thing(self, one: str, other: str) -> tuple[bool, bool]:
        """Do two sources say they speak of one thing? By a word like "equally", or by naming it: "the same survey"."""
        if (one, other) not in self._same:
            a, b = self.docs[one], self.docs[other]
            told = {concept(m["thing"]) if m["thing"] else "" for body in (a, b) for m in SAME_THING.finditer(body)}
            self._same[one, other] = "" in told, bool(told and told & content(a) & content(b))
        return self._same[one, other]


def figures(record: Record, cited: bool = True) -> Figures:
    key = "cited" if cited else "trusted"
    if key not in record.memo:
        record.memo[key] = Figures(record.cited if cited else record.trusted)
    return record.memo[key]


# --- changes: "cut by 40%", "up 10 points", "twice as fast", "30 fewer errors" ----------------------------------

DOWN = re.compile(r"\b(?:reduc\w*|cut(?:s|ting)?|lower(?:ed|ing|s)?|decreas\w*|drop(?:s|ped|ping)?|fell|fall(?:s|en|ing)?|shr[aiu]nk\w*|sav(?:e|ed|es|ing|ings)|declin\w*|loss(?:es)?|lost|trim(?:s|med|ming)?|slash(?:es|ed|ing)?|shorten\w*|slim(?:s|med|ming)?)\b", re.I)
UP = re.compile(r"\b(?:increas\w*|rais(?:e|ed|es|ing)|rose|ris(?:e|es|en|ing)|gr[eo]w(?:n|s|ing|th)?|gain\w*|boost\w*|climb\w*|expand\w*)\b", re.I)
BETTER = re.compile(r"\bimprov\w*", re.I)       # up for accuracy, down for waiting time, so on its own it has no direction
MORE_IS_BETTER = re.compile(r"\b(?:accuracy|precision|recall|coverage|conversion|uptime|retention|satisfaction|availability|throughput|attendance|sales|revenue)\b", re.I)
MORE_AFTER = re.compile(r"\s*(?:more(?! than)|higher|larger|bigger|greater|extra|longer)\b|\s+(?:[a-z-]+\s+){0,2}(?:increase|rise|growth|gain|jump|boost|uplift)\b", re.I)
LESS_AFTER = re.compile(r"\s*(?:less(?! than)|fewer|lower|smaller|shorter|cheaper)\b|\s+(?:[a-z-]+\s+){0,2}(?:decrease|reduction|drop|fall|saving|cut|decline)\b", re.I)
SPEED_AFTER = re.compile(r"\s*(?:as\s+)?(?P<word>faster|quicker|fast|quick|quickly|slower)\b", re.I)
TIMES_AFTER = re.compile(r"\s+(?:(?:as\s+)?(?:fast|quick|quickly)|faster|quicker|slower|higher|more|fewer|less|as (?:many|much|high|large|big))\b", re.I)
LEVEL_BEFORE = re.compile(rf"\b(?:to|at|from|of|with|is|was|were|now|only|a|an|the|reached|scored|between)\s+(?:{LOOSELY})?$", re.I)
OF_THE_FIRST = re.compile(r"\s*of\s+(?:its|their|the|his|her|our|my|what)\b\s*(?:it\b|they\b|\w+\s+)?(?:original|former|previous|old|first|earlier|size|was\b|were\b)?", re.I)


def _role(text: str, q: qty.Quantity) -> str:
    """In "from 12% to 7%" one number is the level before the change and the other the level after it. "By 5%" is neither."""
    lead = text[max(0, q.start - 40):q.start]
    if re.search(rf"\b(?:up|close|next|equal|similar|compared) to\s+(?:{LOOSELY})?$", lead, re.I):
        return ""   # "by up to 40%"
    if re.search(rf"\bfrom\s+(?:{LOOSELY})?$", lead, re.I):
        return "before"
    return "after" if re.search(rf"\b(?:to|now)\s+(?:{LOOSELY})?$", lead, re.I) else ""


@dataclass(frozen=True)
class Shift:
    """A change the line claims: how much, of what kind, and which way."""
    q: qty.Quantity
    kind: str      # percent, points, left ("to 40% of its size"), times, cut ("halved"), multiple ("doubled"), difference
    way: int = 0   # +1 up, -1 down, 0 when the line does not say
    speed: str = ""   # "faster" or "slower"


def _way(text: str, q: qty.Quantity) -> int:
    """Words right after the number beat the verb before it: "sold 30% more after cutting prices" goes up."""
    after = text[q.end:q.end + 40]
    if LESS_AFTER.match(after):
        return -1
    if MORE_AFTER.match(after):
        return 1
    begin, _ = clause_around(text, q.start, q.end)
    verbs = [(m.start(), -1) for m in DOWN.finditer(text[begin:q.start])] + [(m.start(), 1) for m in UP.finditer(text[begin:q.start])]
    if verbs:
        return max(verbs)[1]
    whole = text[slice(*clause_around(text, q.start, q.end))]
    return 1 if BETTER.search(text[begin:q.start]) and MORE_IS_BETTER.search(whole) else 0


def _is_change(text: str, q: qty.Quantity) -> bool:
    """Does this number measure a change ("cut by 40%") rather than a level ("cut to 40%")?"""
    begin, _ = clause_around(text, q.start, q.end)
    lead, after = text[begin:q.start], text[q.end:q.end + 40]
    changed = bool(DOWN.search(lead) or UP.search(lead) or BETTER.search(lead))
    if re.search(rf"\bby\s+(?:{LOOSELY})?$", lead, re.I):
        return changed or bool(DOWN.search(text) or UP.search(text) or BETTER.search(text))
    if MORE_AFTER.match(after) or LESS_AFTER.match(after) or SPEED_AFTER.match(after):
        return True
    if q.dimension != "percent" or LEVEL_BEFORE.search(lead) or not changed:
        return False
    return not (re.match(r"\s*of\b", after) and not DOWN.search(lead))   # "raised 80% of the money" is a level, "cut 40% of the cost" is a change


def shifts(line: str, moves: list[qty.Change]) -> list[Shift]:
    out = []
    for q in qty.extract(line):
        after = line[q.end:q.end + 40]
        speed = SPEED_AFTER.match(after)
        word = "" if not speed else "slower" if speed["word"].lower() == "slower" else "faster"
        if q.dimension == "times":
            if TIMES_AFTER.match(after):
                out.append(Shift(q, "times", 0 if word else _way(line, q), word))
        elif q.dimension == "points":
            out.append(Shift(q, "points", _way(line, q)))
        elif q.dimension == "percent" and _role(line, q) == "after" and (OF_THE_FIRST.match(after) or moves and all(m.before.dimension != "percent" for m in moves)):
            out.append(Shift(q, "left"))
        elif q.dimension == "percent" and _is_change(line, q):
            out.append(Shift(q, "percent", 0 if word else _way(line, q), word))
        elif q.dimension != "rank" and _is_change(line, q) and any(_measure(Shift(q, "difference"), m) for m in moves):
            out.append(Shift(q, "difference", 0 if word else _way(line, q), word))   # "saved 10 minutes" is a plain amount unless a change is on record
    for m in re.finditer(r"\btwice as (?:fast|quick|quickly)\b", line, re.I):
        out.append(Shift(qty.Quantity(2, "times", start=m.start(), end=m.start() + len("twice"), text="twice", amount=2), "times", 0, "faster"))
    for m in re.finditer(r"\b(?:doubled|doubling|tripled|tripling|halved|halving|in half(?! an?\b))\b", line, re.I):
        said, before = m.group().lower(), line[max(0, m.start() - 24):m.start()]
        bound = next((sign for pattern, sign in qty.BOUND if pattern.search(before)), "=")
        factor = 3.0 if said.startswith("tripl") else 2.0   # "halved" is a twofold cut, so "more than halved" means more than twofold
        out.append(Shift(qty.Quantity(factor, "times", bound=bound, start=m.start(), end=m.end(), text=m.group(), amount=factor), "cut" if "hal" in said else "multiple", -1 if "hal" in said else 1))
    return out


@dataclass(frozen=True)
class Outcome:
    """What one recorded change says about one claimed change."""
    move: qty.Change
    agrees: bool
    sums: str
    code: str = "WRONG_BASE_OR_VALUE"
    sure: bool = True       # False for a near miss or an understatement
    related: int = 0
    figure: str = ""        # the change as it is, told the way the line tells it: "11.25 times"


def _whole_percent(q: qty.Quantity, actual: float) -> bool:
    """Percentages in a résumé are rounded, so half a point either way is not a lie. "At least 40%" is a limit, and 39.6% stays below it."""
    return abs(actual - q.value) <= max(0.6, q.step / 2 if q.step < 1 else 0) if q.bound == "=" else qty.satisfies(q, round(actual, 6))


def _measure(shift: Shift, move: qty.Change) -> Outcome | None:
    """Hold a claimed change against a recorded one. None when the two cannot be compared."""
    a, b, q = move.before.value, move.after.value, shift.q
    share, kind = move.before.dimension == "percent", move.before.dimension
    # "Faster" shortens a time and raises a rate. For anything else it says nothing about direction.
    way = shift.way if not shift.speed else 0 if kind != "time" else -1 if shift.speed == "faster" else 1
    wrong_way, figure = bool(way) and (b - a) * way < 0, ""
    went = f"{'an increase' if b > a else 'a decrease'} of"
    if shift.kind == "points":
        if not share:
            return None
        agrees, sums = abs(abs(b - a) - q.value) <= 0.51 * q.step if q.bound == "=" else qty.satisfies(q, abs(b - a)), f"{went} {number(abs(b - a))} percentage points"
        figure = f"{number(abs(b - a))} percentage points"
    elif shift.kind == "difference":
        if q.dimension != kind or q.dimension == "count" and q.noun and not (qty.same_noun(q, move.before) or qty.same_noun(q, move.after)):
            return None
        agrees = qty.satisfies(q, abs(b - a)) or q.bound == "=" and qty.close(abs(b - a), q.value, 0.02)
        figure = _in_unit(b - a, q)
        sums = f"a difference of {figure}"
    elif a <= 0 or b < 0 or b == 0 and shift.kind in ("times", "cut", "multiple"):
        return None   # there is no share of nothing
    elif shift.kind == "percent":
        change = abs(b - a) / a * 100
        agrees, sums = _whole_percent(q, change) or bool(shift.speed) and b > 0 and _whole_percent(q, abs(a / b - 1) * 100), f"{went} {number(change)}%"
        figure = f"{number(change)}%"
    elif shift.kind == "left":
        agrees, sums, wrong_way = _whole_percent(q, b / a * 100), f"{number(b / a * 100)}% of the first value", False
        figure = f"{number(b / a * 100)}%"
    else:
        shrinking = shift.kind == "cut" or shift.speed == "faster" and kind == "time" or shift.way < 0
        factor = a / b if shrinking else b / a
        agrees, sums = qty.satisfies(q, factor) or q.bound == "=" and qty.close(factor, q.value, 0.05), f"a factor of {number(factor)}"
        figure = f"{number(factor)} times" if shift.kind == "times" else ""
        if shift.speed == "slower" and kind == "time":
            sums = f"{'slower' if b > a else 'faster'} by a factor of {number(max(a, b) / min(a, b))}"
    off = abs(abs(b - a) / a * 100 - q.value) if shift.kind == "percent" else 100.0
    close_call = off <= 2 and q.value % 5 == 0 or off <= 0.6     # 28.9% told as 30%, or 39.6% as "at least 40%"
    modest = shift.kind in ("cut", "multiple") and not wrong_way and (a / b if shift.kind == "cut" else b / a) > q.value   # "halved" for a cut to a quarter
    points = shift.kind == "percent" and share and qty.close(abs(b - a), q.value)
    code = "DIRECTION_REVERSED" if wrong_way else "POINTS_VS_PERCENT" if points else "WRONG_BASE_OR_VALUE"
    if points and not wrong_way:
        sums = f"{number(abs(b - a))} percentage points, which is {went} {number(abs(b - a) / a * 100)}%"
    return Outcome(move, agrees and not wrong_way, sums, code, sure=not (close_call or modest) or wrong_way, figure=figure)


def _in_unit(value: float, like: qty.Quantity) -> str:
    """A base-unit value written in the unit of another quantity."""
    factor = like.value / like.amount if like.amount else 1
    amount = number(abs(value) / factor)
    return f"{like.unit}{amount}" if like.unit in qty.CURRENCY else with_unit(amount, like.unit)


def _about(line: str, at: int) -> set[str]:
    return topic(passage(line, at))


def check_changes(line: str, record: Record) -> list[Claim]:
    """Percentages, percentage points, multiples and differences. The base is always the earlier value."""
    page, out = figures(record), []
    for shift in shifts(line, page.moves):
        q, span, words = shift.q, number_in(line, shift.q), _about(line, shift.q.start)
        seen = [replace(o, related=len(words & page.topic(m.source, m.start))) for m in page.moves if (o := _measure(shift, m))]
        good = [o for o in seen if o.agrees]
        if good:
            best = max(good, key=lambda o: o.related)
            out.append(finding(line, span, SUPPORTED, "CALCULATION_AGREES", f"{best.move.before.shown} to {best.move.after.shown} is {best.sums}.",
                               [Quote.take(record.evidence, best.move.source, best.move.start, best.move.end)]))
            continue
        # "Sales rose 20%" says it outright, unless it says the opposite. The 6% in "from 6% to 12%" is a level and not a rise.
        levels = {(m.source, x.start) for m in page.moves for x in (m.before, m.after)}
        stated = [e for e in page.direct if e.dimension == q.dimension and (e.source, e.start) not in levels and qty.satisfies(q, e) and (q.dimension != "count" or qty.same_noun(q, e))] if shift.kind != "left" else []
        against = [e for e in stated if shift.way and _way(page.docs[e.source], e) == -shift.way]
        if stated and len(against) < len(stated):
            e = next(e for e in stated if e not in against)
            out.append(finding(line, span, SUPPORTED, "QUANTITY_AGREES", f"The source states {e.shown}.", quote_at(record, e.source, e.start)))
            continue
        if against and words & page.topic(against[0].source, against[0].start):
            out.append(finding(line, clause_around(line, q.start, q.end), CONTRADICTED, "DIRECTION_REVERSED", f"The record gives {against[0].shown} the other way round.", quote_at(record, against[0].source, against[0].start)))
            continue
        near = [o for o in seen if o.related and o.related == max(o.related for o in seen)]
        if not near:
            other = any(CONDITION.search(body) for body in page.docs.values())
            why = ("The two measurements were taken under different conditions." if other else
                   "The cited source gives no before and after to calculate this change from." if not seen else
                   "The changes in the cited source are about something else.")
            out.append(finding(line, span, INSUFFICIENT, "CHANGE_NOT_ESTABLISHED", why, firm=False))
            continue
        worst = next((o for o in near if o.code != "WRONG_BASE_OR_VALUE"), near[0])
        sure = all(o.sure for o in near) and not q.loose and not _another_pair(q, shift, near, page)
        out.append(finding(line, clause_around(line, q.start, q.end) if worst.code == "DIRECTION_REVERSED" else span, CONTRADICTED, worst.code, f"{worst.move.before.shown} to {worst.move.after.shown} is {worst.sums}.",
                           [Quote.take(record.evidence, worst.move.source, worst.move.start, worst.move.end)], sure))
    return out


CONDITION = re.compile(r"\bat\s+\d[\d,]*\s+(?:[a-z]+ per [a-z]+|(?:concurrent |simultaneous )?(?:users|requests|connections|threads|clients))\b", re.I)


def _another_pair(q: qty.Quantity, shift: Shift, near: list[Outcome], page: Figures) -> bool:
    """"Fell from 50 to 40 in June and to 30 in July": a cut of 40% is right, only not for the pair that was found."""
    if shift.kind not in ("percent", "difference"):
        return False
    used = {(o.move.source, x.start) for o in near for x in (o.move.before, o.move.after)}
    values = [e for e in page.direct if e.is_point and e.dimension == near[0].move.before.dimension and e.value > 0 and not e.loose]
    for a in values:
        for b in values:
            if a is not b and {(a.source, a.start), (b.source, b.start)} - used:
                gap = abs(a.value - b.value)
                if gap and (_whole_percent(q, gap / a.value * 100) if shift.kind == "percent" else qty.satisfies(q, gap)):
                    return True
    return False


# --- levels: "served 40 customers", "kept it at 99.9%", "six months" ---------------------------------------------

def _comparable(q: qty.Quantity, e: qty.Quantity) -> bool:
    """The same kind of number, for the same thing, over the same period."""
    if e.dimension != q.dimension or q.dimension == "count" and not qty.same_noun(q, e):
        return False
    return not q.rate or not e.rate or q.rate == e.rate


def _statistic(text: str, q: qty.Quantity) -> str:
    """"Median", "99th percentile": the name of the statistic a number belongs to."""
    names = [m.group().lower() for m in qty.STATISTIC.finditer(qty.part(text, q))]
    return {"mean": "average", "max": "maximum", "highest": "maximum", "longest": "maximum", "slowest": "maximum", "worst": "maximum", "peak": "maximum",
            "min": "minimum", "lowest": "minimum", "shortest": "minimum", "fastest": "minimum", "best": "minimum"}.get(names[-1], names[-1]) if names else ""


def _one_step_away(q: qty.Quantity, page: Figures) -> bool:
    """Could one simple sum turn the recorded numbers into this one? Then the record does not rule it out."""
    read = [e for e in page.direct if e.is_point and not e.loose and e.low is None and e.value > 0]
    same = [e.value for e in read if e.dimension == q.dimension and (q.dimension != "count" or qty.same_noun(q, e))]
    counts = [e.value for e in read if e.dimension in ("count", "times")]
    sums = [x + y for i, x in enumerate(same) for y in same[i + 1:]] + [abs(x - y) for i, x in enumerate(same) for y in same[i + 1:]]
    if q.dimension == "percent":
        sums += [x / y * 100 for x in counts for y in counts if x < y] + [abs(x - y) / x * 100 for x in counts for y in counts if x != y]
    elif q.dimension != "count" and q.is_point:
        sums += [x * n for x in same for n in counts] + [x / n for x in same for n in counts]
    if q.dimension == "calendar":
        sums += [e.value / 86_400 / 30.44 for e in read if e.dimension == "time" and e.value >= 7 * 86_400]
    return any(qty.satisfies(q, x) for x in sums)


def _fits_period(q: qty.Quantity, period: Interval) -> bool:
    """June to June is twelve months to some and thirteen to others, and "2019 to 2022" is anything from two years to four."""
    low, high = period.readings
    if q.dimension == "calendar" and (q.exact or not q.is_point):
        return qty.satisfies(q, _lasted(period, q.exact))
    if q.dimension == "calendar":
        return any(qty.satisfies(q, m) or qty.completed(q, m) for m in range(max(low, 0), high + 1) if m) or period.precision == "year" and low <= q.value <= high
    return q.dimension == "time" and q.value >= 86_400 and period.precision == "day" and any(qty.satisfies(q, d * 86_400) for d in (period.days - 1, period.days))


def _lasted(period: Interval, exact: bool = False) -> qty.Quantity:
    """How long a period was, to hold a limit against. With days on record that is known. January to June counts as six months, both ends included.
    "2019 to 2022" leaves two to four years open, so "at least three years" has to hold for the shortest of them too."""
    low, high = period.readings
    if period.precision == "day":
        low = high = period.length
    elif period.precision == "month" and not exact:
        low = high
    return qty.Quantity(high, "calendar", amount=high, low=low, high=high, unit="months", source=period.source, start=period.start, end=period.end)


def check_levels(line: str, record: Record) -> list[Claim]:
    page, everywhere, out = figures(record), figures(record, cited=False), []
    moving = {s.q.start for s in shifts(line, page.moves)}
    for q in qty.extract(line):
        span = number_in(line, q)
        if q.start in moving or q.dimension in ("points", "times"):
            continue
        words = _about(line, q.start)
        if q.text.lower() == "one" and re.match(rf"\s+of\s+(?:the |our |my )?(?:\d|{qty.WORDS})", line[q.end:], re.I):
            continue        # "one of eight volunteers" counts the eight
        if found := _role_in_change(line, q, span, words, page, record) or _period_level(line, q, span, page, record) or _other_base(line, q, span, page, record):
            out.append(found)
            continue
        alike = [e for e in page.direct if _comparable(q, e)]
        worked_out = [e for e in page.derived if e.dimension == q.dimension and (q.dimension != "count" or e.noun == "*" or qty.same_noun(q, e)) and (not q.rate or not e.rate or q.rate == e.rate)]
        fit = [e for e in alike if qty.satisfies(q, e) or e.is_point and qty.completed(q, e.value)]
        shares = any(e.rate or qty.per_unit(e, page.docs[e.source]) for e in alike)
        # A true count of the noun outranks a product that happens to match: 45 runs do not make 45 scenarios.
        fit += [e for e in worked_out if qty.satisfies(q, e) and (not alike or e.noun != "*" or shares or q.dimension != "count")]
        if fit:
            best = max(fit, key=lambda e: (len(words & page.topic(e.source, e.start)), not e.derivation))
            how = f"{best.derivation} = {number(best.value / (q.value / q.amount if q.amount else 1))}." if best.derivation else f"The source states {_in_words(best)}."
            clash = _each_or_total(line, q, [e for e in fit if not e.derivation], page) if not best.derivation else None
            out.append(finding(line, span, CONTRADICTED, "PER_ITEM_VS_TOTAL", clash[1], quote_at(record, clash[0].source, clash[0].start)) if clash else
                       finding(line, span, SUPPORTED, "QUANTITY_AGREES", how, quote_at(record, best.source, best.start)))
            continue
        nameless = [e for e in page.direct if e.dimension == q.dimension == "count" and not e.noun and e.value == q.value and e.is_point]
        if len(nameless) == 1 and (clash := _each_or_total(line, q, nameless, page)):   # "we packed 60 each"
            out.append(finding(line, span, CONTRADICTED, "PER_ITEM_VS_TOTAL", clash[1], quote_at(record, clash[0].source, clash[0].start)))
            continue
        out.append(_mismatch(line, q, span, words, alike, page, everywhere, record))
    return [c for c in out if c]


def _in_words(e: qty.Quantity) -> str:
    """The recorded amount with what limits it: "at least 40", "40 to 60"."""
    if e.low is None or e.high is None:
        return told(e)
    low, high = show(e.low, e), show(e.high, e)
    return f"{low.removesuffix(high.lstrip('0123456789.,'))} to {high}"     # "6 to 19 minutes"


def _breaks(q: qty.Quantity, e: qty.Quantity) -> str | None:
    """An amount that the record allows and the line does not."""
    other = bounds.counterexample(qty.allowed(e), qty.allowed(q), q.value / q.amount if q.amount else 1.0)
    return None if other is None else next((x.shown for x in (q, e) if x.value == other), None) or show(other, q)


# Both ends were really reached: "15 to 40 an hour, depending on the day", "anything from 6 to 19 minutes".
REALLY_VARIED = re.compile(r"\b(?:depend(?:ing|s|ed) on|anything (?:from|between)|anywhere (?:from|between)|rang(?:ed|ing|es) (?:from|between)|var(?:ied|ies|ying)|fluctuat\w+|swung|some(?:times| days| weeks| nights))\b", re.I)


def _left_open(line: str, q: qty.Quantity, span: tuple[int, int], e: qty.Quantity, record: Record, firm: bool = False) -> Claim:
    """The record allows the claimed amount and other amounts too. One of those others is the whole reason, so it is named."""
    other, quotes = _breaks(q, e), quote_at(record, e.source, e.start)
    if other and e.low is not None and e.high is not None and not q.is_point and REALLY_VARIED.search(e.sentence):       # a limit has to hold every time, and once it did not
        return finding(line, span, CONTRADICTED, "NOT_ALWAYS", f"The record gives {_in_words(e)}, and both were reached. {other} is not {told(q)}.", quotes, firm=firm)
    why = f"That allows {other}, and {other} is not {told(q)}." if other else f"That does not establish {told(q)}."
    return finding(line, span, INSUFFICIENT, "QUANTITY_LEFT_OPEN", f"The record gives {_in_words(e)}. {why}", quotes, firm=firm)


NOT_COMPARED = re.compile(r"\b(?:up to|maximum|minimum|within|exceed\w*)\b", re.I)        # "up to 140 covers a night" is the best night and not every night


def _keeps_the_limit(q: qty.Quantity, e: qty.Quantity) -> bool:
    """"About 60" may be more than 50. It is not more than 60, although it might turn out to be."""
    plainly = q.bound in qty.ROUGHLY or (e.value > q.value if ">" in q.bound else e.value < q.value)
    return qty.satisfies(q, e) and (e.bound == "=" or plainly)


def with_figures(line: str, record: Record) -> str | None:
    """The line with the recorded figure in place of a limit: "less than two DVDs" becomes "one DVDs".

    Code has compared the two already, and a model that compares them again gets it wrong. It wrote that one DVD "directly
    contradicts" less than two. What is left to judge is whether the figure belongs there. If the wrong one was picked,
    the sentence is false, and the model has to refuse it.
    """
    page, put = figures(record), []
    moving = {shift.q.start: shift for shift in shifts(line, page.moves)}
    for q in qty.extract(line):
        place, words = qty.limit(line, q), _about(line, q.start)
        if not place or q.loose or NOT_COMPARED.search(line[slice(*place)]) or any(e.dimension == q.dimension and e.value == q.value for e in page.direct):
            continue        # "four were hospitalised" next to "fewer than four": the record gives the limit itself, and then its own words decide
        if shift := moving.get(q.start):
            fit = [(len(words & page.topic(m.source, m.start)), 0.0, o.figure) for m in page.moves if (o := _measure(shift, m)) and o.agrees and o.figure]
        else:
            real = [e for e in page.direct if e.dimension == q.dimension and e.is_point and e.low is None and not e.loose and _keeps_the_limit(q, e)]
            named = [e for e in real if _comparable(q, e)] or [e for e in real if q.dimension == "count" and (not e.noun or e.guessed or qty.OF_THEM.match(page.docs[e.source], e.end))]      # "46 trees, 18 of them pines"
            fit = [(len(words & page.topic(e.source, e.start)), -abs(e.value - q.value), told(e)) for e in named]        # a limit is told around the real figure, so the nearest one is meant
            fit = fit or [(0, 0.0, f"{p.months} months") for p in page.periods if q.dimension == "calendar" and p.precision != "year" and _fits_period(q, p)]
        if fit:
            put.append((*place, max(fit)[2], q))
    for start, end, figure, q in reversed(put):
        line = f"{line[:start]}{figure}{_counted(line[end:], q, figure)}"
    return line if put else None


MANY = {"person": "people", "child": "children", "man": "men", "woman": "women"}


def _counted(rest: str, q: qty.Quantity, figure: str) -> str:
    """"One DVD" after "less than two DVDs", and "three ferry pilots" after "more than one ferry pilot"."""
    noun, one = next((m for m in re.finditer(r"[A-Za-z]{2,}", rest) if q.noun and stem(m[0]) == q.noun), None), figure.lower() in ("one", "1")
    if not noun or one == (q.value == 1):
        return rest
    word = noun[0]
    if one:
        word = next((single for single, many in MANY.items() if many == word), None) or (f"{word[:-3]}y" if word.endswith("ies") else word[:-2] if word.endswith(("ches", "shes", "sses", "xes")) else word.removesuffix("s"))
    else:
        word = MANY.get(word) or (f"{word[:-1]}ies" if re.search(r"[^aeiou]y$", word) else f"{word}es" if word.endswith(("ch", "sh", "ss", "x")) else f"{word}s")
    return f"{rest[:noun.start()]}{word}{rest[noun.end():]}"


def _role_in_change(line: str, q: qty.Quantity, span: tuple[int, int], words: set[str], page: Figures, record: Record) -> Claim | None:
    """"Reduced to X" has to be the level after the change, and "from X" the level before it."""
    role = _role(line, q)
    alike = [m for m in page.moves if m.before.dimension == q.dimension and (q.dimension != "count" or not q.noun or qty.same_noun(q, m.before) or qty.same_noun(q, m.after))]
    if not role or not alike or any(qty.satisfies(q, getattr(m, role)) for m in alike):
        return None
    other = "after" if role == "before" else "before"
    about = [m for m in alike if words & page.topic(m.source, m.start)]
    if not about:
        return None
    move = next((m for m in about if qty.satisfies(q, getattr(m, other))), None)
    quotes = [Quote.take(record.evidence, about[0].source, about[0].start, about[0].end)]
    if move:
        return finding(line, span, CONTRADICTED, "DIRECTION_REVERSED", f"{q.shown} is the value {other} the change. The value {role} it is {getattr(move, role).shown}.", quotes)
    if any(e.dimension == q.dimension and qty.satisfies(q, e) for e in page.direct):
        return None
    sure = len(alike) == 1 and qty.rules_out(q, getattr(alike[0], role)) and len({e.value for e in page.direct if e.dimension == q.dimension}) == 2
    return finding(line, span, CONTRADICTED, "VALUE_MISMATCH", f"The value {role} the change is {getattr(about[0], role).shown}, not {q.shown}.", quotes, sure)


def adds_up(q: qty.Quantity, page: Figures) -> int | None:
    """The months that several dated periods cover together, when that is the length of time claimed."""
    spans = [p for p in page.periods if p.precision != "year"]
    union = union_months(spans) if len(spans) > 1 else 0
    return union if q.dimension == "calendar" and any(qty.satisfies(q, m) for m in range(max(1, union - len(spans)), union + 1)) else None


def _period_level(line: str, q: qty.Quantity, span: tuple[int, int], page: Figures, record: Record) -> Claim | None:
    """A length of time that the recorded dates bear out."""
    if q.dimension not in ("calendar", "time") or any(_comparable(q, e) and qty.satisfies(q, e) for e in page.direct):
        return None
    period = next((p for p in page.periods if _fits_period(q, p)), None)
    if period:
        shown = f"{period.days} days" if q.dimension == "time" else f"{period.months} month{'' if period.months == 1 else 's'}"
        return finding(line, span, SUPPORTED, "QUANTITY_AGREES", f"{page.docs[period.source][period.start:period.end]} is {shown}, counting both ends.",
                       [Quote.take(record.evidence, period.source, period.start, period.end)])
    return None


def _other_base(line: str, q: qty.Quantity, span: tuple[int, int], page: Figures, record: Record) -> Claim | None:
    """"Rang 240 donors and got 25% of them back", when the record has 24 of the 96 who answered."""
    if q.dimension != "percent" or not q.is_point or not re.match(r"\s+of\s+(?:them|which|whom)\b", line[q.end:], re.I):   # "of those who answered" names a base of its own
        return None
    whole = next((p for p in reversed(qty.extract(line)) if p.end <= q.start and p.dimension == "count" and p.is_point), None)
    shares = [e for e in page.derived if e.base and qty.satisfies(q, e)]
    if not whole or not shares or any(qty.close(e.base, whole.value) for e in shares) or not any(e.dimension == "count" and qty.satisfies(whole, e) for e in page.direct):
        return None
    counts, meant = [e.value for e in page.direct if e.dimension == "count"], whole.value * q.value / 100
    reached = [*counts, *(x + y for i, x in enumerate(counts) for y in counts[i + 1:]), *(abs(x - y) for i, x in enumerate(counts) for y in counts[i + 1:])]
    e = shares[0]
    actual = e.value * e.base / whole.value
    return finding(line, span, CONTRADICTED, "WRONG_BASE_OR_VALUE", f"{q.shown} is {e.derivation}. Of {whole.shown} it is {number(actual)}%.",
                   quote_at(record, e.source, e.start), firm=not any(qty.close(x, meant, 0.02) for x in reached))


EACH = re.compile(r"\b(?:each|apiece|(?:per|a) (?:head|person|customer|guest|item|unit|shop|child|pupil|student|player|ticket|visit|seat|place|car|room|box))\b", re.I)
TOTAL = re.compile(r"\b(?:in total|in all|altogether|between (?:them|us)|combined|overall|total(?:s|led|ling)?)\b", re.I)


BETWEEN = re.compile(rf"[^,.;:]{{0,40}}?\bbetween (?:the |our )?(?:\d+|{qty.WORDS})\b(?!\s*(?:and|to|[-–])\b)", re.I)     # "60 hampers between eight volunteers"


def _each_or_total(line: str, q: qty.Quantity, same: list[qty.Quantity], page: Figures) -> tuple[qty.Quantity, str] | None:
    """The right amount, told per item when the record gives the total, or the other way round."""
    said = _spread(line, q)
    for e in same[:1]:
        there = _spread(page.docs[e.source], e)
        if there == "total" and q.rate and not e.rate and said != "total":
            return e, f"The record gives {e.shown} as the total, not for each {q.rate}."
        if (said, there) == ("each", "total"):
            return e, f"The record gives {e.shown} as the total, not for each one."
        if (said, there) == ("total", "each"):
            return e, f"The record gives {e.shown} for each one, not in total."
    return None


def _spread(text: str, q: qty.Quantity) -> str:
    """"each", "total" or "": the words directly around a number, up to the next number or the end of the clause."""
    after = re.split(r"[,.;:](?:\s|$)|\s\S?\d|\s(?:and|but|while)\s", text[q.end:q.end + 60])[0]
    before = re.split(r"[,.;:]\s|\d", text[max(0, q.start - 24):q.start])[-1]
    each, total = bool(EACH.search(after)), bool(TOTAL.search(after) or TOTAL.search(before) or BETWEEN.match(text, q.end))
    return "each" if each and not total else "total" if total and not each else ""


DENIED = re.compile(r"\b(?:not|never|no longer|without|neither|nor|fail(?:ed|s)? to|cannot|instead of|rather than)\b|n['’]t\b", re.I)
OFFSET = re.compile(r"\s+(?:ago|later|earlier|before|after|prior|from now|apart|short|shy)\b", re.I)      # "5 years ago" is a point in time and not a length
TURNING_POINT = re.compile(r"\b(?:before|after|until|till|by the time|since)\s+(?:[\w'’]+\s+){0,3}$", re.I)       # "before she was 15 years old"


SEASON = re.compile(r"\d{4}[-–/]\d\d")
IN_MAY = re.compile(r"(?:\b(?:in|of|by|since|until|till|from|to|during|before|after|last|early|late|mid)[ -]|\d(?:st|nd|rd|th)? )(?P<may>May)\b|\b(?P<dated>May)(?= \d)")      # the month, not the verb


def _dates(text: str) -> set[str]:
    """Dates and labels, each with the word that turns it into another stretch of time: "before 2018" is not 2018."""
    def side(at: int) -> str:
        found = re.search(r"\b(before|after|until|till|since|by)\s+(?:[\w-]+\s+){0,2}$", text[max(0, at - 30):at], re.I)
        return f"{found[1].lower()} " if found else ""
    found = [(m.start(), m.group().lower()[:None if m.group().isdigit() else 3]) for m in MARK.finditer(text)]
    found += [(m.start(), m.group().lower()) for m in qty.NAMES.finditer(text)] + [(m.start(m.lastgroup), "may") for m in IN_MAY.finditer(text)]
    return {side(at) + name for at, name in found}


def _rules_it_out(line: str, q: qty.Quantity, e: qty.Quantity, alike: list[qty.Quantity], shared: set[str], page: Figures) -> bool:
    """May this recorded number refute the claimed one for good? Only when it is about the same thing, and when no usual way of telling numbers explains the gap."""
    return all((
        _about_the_same(line, q, e, alike, shared, page), q.low is None,
        not qty.close(q.value, e.value),                                                                   # "more than 6 million" for exactly 6 million
        not (q.dimension == "count" and q.bound == "=" and not q.exact and q.value < e.value),             # whoever wrote 120 tests also wrote 100
    ))


def _about_the_same(line: str, q: qty.Quantity, e: qty.Quantity, alike: list[qty.Quantity], shared: set[str], page: Figures) -> bool:
    """Is this the recorded number that the line is telling? Nobody can overrule what follows from that, so every question has to be closed.

    Most of these questions come from the VitaminC claims, which other people wrote and labelled. Each was once open and refuted a true one.
    """
    body = page.docs[e.source]
    here, there = line[slice(*clause_around(line, q.start, q.end))], body[slice(*clause_around(body, e.start, e.end))]
    others = [x for x in page.direct if not _comparable(q, x)]
    return all((
        shared, len({qty.allowed(x) for x in alike}) == 1, q.dimension != "rank",
        not q.loose, not e.loose, not q.guessed, not e.guessed, q.rate == e.rate,
        len({_statistic(line, q), _statistic(body, e)} - {""}) < 2,
        not qty.per_unit(e, body), not _one_step_away(q, page), not (q.dimension == "calendar" and page.periods),
        not DENIED.search(here), not DENIED.search(there),                                                 # "did not have 20 episodes"
        not OFFSET.match(line, q.end), not OFFSET.match(body, e.end), not TURNING_POINT.search(line[:q.start]),
        not (_dates(line) and _dates(page.passage(e.source, e.start)) and _dates(line) != _dates(page.passage(e.source, e.start))),      # another day, another count
        not any(p.start != q.start and _comparable(p, e) and qty.satisfies(p, e) for p in qty.extract(line)),   # the recorded number answers another part of the line
        not any(qty.close(x.amount, q.amount) or x.dimension == q.dimension and qty.satisfies(q, x) for x in others),       # "fifteen states" for "15 members": a mix-up or a synonym
        not any(x.dimension == q.dimension and (not x.noun or x.guessed) and not qty.rules_out(q, x) for x in others),                  # "over 87,000 have recovered"
        not any({x.dimension, q.dimension} == {"time", "calendar"} for x in others),                       # 8 weeks and two months
    ))


def _shared(words: set[str], e: qty.Quantity, page: Figures) -> set[str]:
    """What the line and the sentence with this number have in common, apart from the thing that is counted."""
    return words & page.topic(e.source, e.start) - ({concept(e.noun)} if e.noun else set())


def _mismatch(line: str, q: qty.Quantity, span: tuple[int, int], words: set[str], alike: list[qty.Quantity], page: Figures, everywhere: Figures, record: Record) -> Claim | None:
    """Nothing in the cited sources gives this number. Do they rule it out, or only leave it open?"""
    said = told(q)
    twins = [e for e in page.direct if e.dimension == q.dimension == "count" and qty.satisfies(q, e) and not qty.same_noun(q, e)]
    made = next((e for e in page.derived if e.dimension == q.dimension == "count" and qty.satisfies(q, e)), None)
    if q.dimension == "count" and not alike and twins:
        return None   # the same number with an unfamiliar noun: a question of meaning
    elsewhere = [e for e in everywhere.direct if e.source not in record.citations and _comparable(q, e) and qty.satisfies(q, e)]
    if elsewhere:
        e = elsewhere[0]
        return finding(line, span, INSUFFICIENT, "CITATION_DOES_NOT_COVER", f"{e.source} states this, but it is not cited.", quote_at(record, e.source, e.start), firm=False)
    if q.dimension in qty.MONEY:
        foreign = [e for e in page.direct if e.dimension in qty.MONEY and e.dimension != q.dimension]
        if foreign and not alike and any(qty.close(e.value, q.value) for e in foreign):
            return finding(line, span, CONTRADICTED, "UNIT_CHANGED", "The amount matches but the currency does not.", quote_at(record, foreign[0].source, foreign[0].start), firm=q.bound == "=")
    other_rate = [e for e in page.direct if q.rate and e.rate and e.rate != q.rate and e.dimension == q.dimension and (q.dimension != "count" or qty.same_noun(q, e)) and e.is_point]
    if not alike and other_rate:
        e = other_rate[0]
        sure = len({x.value for x in other_rate}) == 1 and qty.close(e.value, q.value) and q.is_point and bool(words & page.topic(e.source, e.start))
        return finding(line, span, CONTRADICTED if qty.close(e.value, q.value) else INSUFFICIENT, "UNIT_CHANGED" if qty.close(e.value, q.value) else "UNSUPPORTED_QUANTITY",
                       f"The record gives {e.shown} per {e.rate}, not per {q.rate}.", quote_at(record, e.source, e.start), sure)
    if adds_up(q, page):       # 14 months of work and 4 of an internship are 18 months of something, but not of work
        return finding(line, span, CONTRADICTED, "PERIODS_ADDED_UP", f"{said[0].upper()}{said[1:]} is every dated period added together. That is right only if all of them were what the line says.",
                       [Quote.take(record.evidence, p.source, p.start, p.end) for p in page.periods], firm=False)
    if q.dimension == "calendar" and not alike and page.periods:
        p = max(page.periods, key=lambda p: len(words & page.topic(p.source, p.start)))
        if (q.exact or not q.is_point) and qty.relation(q, _lasted(p, q.exact)) == INSUFFICIENT:
            return _left_open(line, q, span, _lasted(p, q.exact), record)
        shown = f"{page.docs[p.source][p.start:p.end]} is {f'{p.days} days' if p.months < 2 else f'{p.months} months'}, counting both ends, not {said}."
        unlike = re.match(r"[- ]?old\b|\s+of age\b", line[q.end:], re.I) or SEASON.fullmatch(page.docs[p.source][p.start:p.end])     # an age, or "the 2016–17 season"
        return finding(line, span, CONTRADICTED, "VALUE_MISMATCH", shown, [Quote.take(record.evidence, p.source, p.start, p.end)],
                       len(page.periods) == 1 and bool(words & page.topic(p.source, p.start)) and not q.loose and not unlike and (q.bound == "=" or abs(p.length - q.value) >= 1) and not DENIED.search(line[slice(*clause_around(line, q.start, q.end))]))
    if open_ends := [e for e in alike if qty.relation(q, e) == INSUFFICIENT and (not e.is_point or e.low is not None or not q.is_point or q.exact)]:
        e = max(open_ends, key=lambda x: len(words & page.topic(x.source, x.start)))
        sharp = q.bound not in qty.ROUGHLY and e.bound not in qty.ROUGHLY       # how far "about 40" reaches is a convention, and a reader may see it otherwise
        return _left_open(line, q, span, e, record, sharp and _about_the_same(line, q, e, alike, _shared(words, e, page), page))
    ruled_out = [e for e in alike if qty.rules_out(q, e)]
    if not alike or len(ruled_out) < len(alike):
        return finding(line, span, INSUFFICIENT, "UNSUPPORTED_QUANTITY", f"No cited source gives {said}.", firm=False)
    e = max(alike, key=lambda x: len(words & page.topic(x.source, x.start)))
    shared = _shared(words, e, page)
    if not shared and q.dimension != "count":   # the only percentage on record may be about something else entirely
        return finding(line, span, INSUFFICIENT, "UNSUPPORTED_QUANTITY", f"No cited source gives {said}. The nearest is {told(e)}.", quote_at(record, e.source, e.start), firm=False)
    sure = _rules_it_out(line, q, e, alike, shared, page)
    twin = twins[0].shown if twins else made.derivation if made else ""
    code = "VALUE_MISMATCH" if q.dimension != "count" else "COUNTED_UNIT_CHANGED" if twin else "COUNT_MISMATCH"
    why = f"The record gives {_in_words(e)}, not {said}." if q.dimension != "count" else f"The record gives {_in_words(e)} for this, not {said}.{f' {said} is {twin}, which counts something else.' if made and not twins else f' {said} counts something else there.' if twin else ''}"
    return finding(line, span, CONTRADICTED, code, why, quote_at(record, e.source, e.start), sure)


# --- dates ---------------------------------------------------------------------------------------------------

UNBROKEN = re.compile(r"\b(?:continuous(?:ly)?|without (?:a |any )?(?:break|gap|interruption)s?|uninterrupted(?:ly)?|unbroken|non-?stop)\b", re.I)


def check_dates(line: str, record: Record) -> list[Claim]:
    """Overlapping jobs count once, a gap is not "continuous", and a start date is not a matter of taste."""
    page, out = figures(record), []
    spans = [p for p in page.periods if p.precision != "year"]
    quotes = [Quote.take(record.evidence, p.source, p.start, p.end) for p in spans]
    claimed = intervals(line)
    if len(spans) > 1:
        union, naive = union_months(spans), sum(p.months for p in spans)
        for q in qty.extract(line):
            if q.dimension != "calendar" or any(_fits_period(q, p) for p in spans) or any(_comparable(q, e) and qty.satisfies(q, e) for e in page.direct):
                continue
            if adds_up(q, page):
                out.append(finding(line, (q.start, q.end), SUPPORTED, "QUANTITY_AGREES", f"The dated periods cover {union} different months.", quotes))
            elif naive != union and qty.satisfies(q, naive):
                out.append(finding(line, (q.start, q.end), CONTRADICTED, "OVERLAP_COUNTED_TWICE",
                                   f"The dated periods overlap. They cover {union} different months, not {naive}.", quotes))
        unbroken = UNBROKEN.search(line)
        inside = [p for p in spans if not claimed or p.first <= claimed[0].last and claimed[0].first <= p.last]
        if unbroken and gap_months(inside):
            out.append(finding(line, unbroken.span(), CONTRADICTED, "GAP_IN_DATES", f"The dated periods leave {gap_months(inside)} month(s) uncovered.", quotes))
    for c in claimed:
        if len(page.periods) == 1 and c.precision == page.periods[0].precision:
            p = page.periods[0]
            outside = c.first < p.first or c.last > p.last
            if (c.first, c.last) != (p.first, p.last) and outside and _about(line, c.start) & page.topic(p.source, p.start):
                out.append(finding(line, (c.start, c.end), CONTRADICTED, "DATES_DIFFER", f"The record gives {page.docs[p.source][p.start:p.end]}.",
                                   [Quote.take(record.evidence, p.source, p.start, p.end)]))
    named = {m for body in page.docs.values() for m in months_named(body)} | {p.first.year * 12 + p.first.month - 1 for p in page.periods}
    recorded = [(month, source, a) for source, body in page.docs.items() for month, a, _ in starts(body)]
    for month, a, b in starts(line):
        about = [r for r in recorded if _about(line, a) & page.topic(r[1], r[2])]
        if len({m for m, _, _ in recorded}) == 1 and about and month not in named:
            out.append(finding(line, (a, b), CONTRADICTED, "START_DATE_MISMATCH", "The record gives a different start date.", quote_at(record, about[0][1], about[0][2])))
    return out


# --- sources that disagree, and values that were corrected ------------------------------------------------------

SAME_THING = re.compile(r"\bsame (?P<thing>\w+)|\b(?P<cue>equally|neither)\b", re.I)
MARK = re.compile(rf"\b(?:{'|'.join(m for m in MONTHS if m != 'may')}|{WEEKDAY}|(?:19|20)\d\d|spring|summer|autumn|winter|morning|afternoon|evening|night|first|second|third|last|next)\b", re.I)


def _marks(text: str) -> set[str]:
    """Words that tell two otherwise equal facts apart: months, years, names, and labels such as "week 4"."""
    names = {t.low for t in tokens(text) if t.start and t.text[0].isupper() and t.low not in MONTHS} | {m.group().lower() for m in qty.NAMES.finditer(text)}
    return {m.group().lower()[:None if m.group().isdigit() else 3] for m in MARK.finditer(text)} | names


def _same_slot(q: qty.Quantity, r: qty.Quantity, page: Figures) -> bool:
    """Do both sentences answer the same question? Forty tickets in March and fifty-five in April are two facts."""
    said, there = page.topic(q.source, q.start), page.topic(r.source, r.start)
    cue, named = page.same_thing(q.source, r.source)
    if cue and said & there or named:
        return True
    alike = len(said & there) / max(1, min(len(said), len(there)))
    return alike >= 0.75 and _marks(page.passage(q.source, q.start)) == _marks(page.passage(r.source, r.start))


def check_conflicts(line: str, record: Record) -> list[Claim]:
    """Two sources, one question, two answers, and nothing to choose between them."""
    page = figures(record, cited=False)
    if len(page.docs) < 2:
        return []
    for p in qty.extract(line):
        used = [q for q in page.direct if q.source in record.cited and _comparable(p, q) and qty.satisfies(p, q)]
        for q in used:
            for r in page.direct:
                safe = p.bound in (">", ">=") and qty.satisfies(p, r)   # "at least 300" holds whichever of 300 and 450 is right
                if r.source != q.source and not safe and _comparable(q, r) and qty.rules_out(replace(q, bound="="), r) and _same_slot(q, r, page):
                    return [finding(line, (0, len(line)), INSUFFICIENT, "SOURCES_DISAGREE", f"{q.source} says {q.shown} and {r.source} says {r.shown}. Neither replaces the other.",
                                    quote_at(record, q.source, q.start) + quote_at(record, r.source, r.start))]
    titles = {s: m for s, body in page.docs.items() if (m := re.search(r"\b(?:job )?(?:title|role|status) is ([^.]+)", body, re.I))}
    said = {m[1].strip().lower() for m in titles.values()}
    if len(said) > 1 and any(t in line.lower() for t in said):
        return [finding(line, (0, len(line)), INSUFFICIENT, "SOURCES_DISAGREE", "Two records give different values and neither replaces the other.",
                        [Quote.take(record.evidence, s, m.start(1), m.end(1)) for s, m in titles.items()])]
    return []


def check_superseded(line: str, record: Record) -> list[Claim]:
    """A value that a later record corrected is no longer evidence for anything."""
    stale = [(q, new) for old, new in record.superseded.items() if old in record.citations for q in qty.extract(record.facts[old], old)]
    stale += [(q, new) for old, start, end, new in record.outdated if old in record.citations for q in qty.extract(record.evidence[old], old) if q.start < end and start < q.end]
    current, out = figures(record, cited=False).direct, []
    for q in qty.extract(line):
        hit = next(((e, new) for e, new in stale if e.dimension == q.dimension and qty.close(e.value, q.value) and (q.dimension != "count" or not e.noun or qty.same_noun(q, e))), None)
        if hit and not any(e.dimension == q.dimension and qty.satisfies(q, e) and (q.dimension != "count" or qty.same_noun(q, e)) for e in current):
            out.append(finding(line, (q.start, q.end), CONTRADICTED, "USES_SUPERSEDED_VALUE", f"{hit[1]} corrects this value in {hit[0].source}.", quote_at(record, hit[1], 0)))
    return out


Check = Callable[[str, Record], list[Claim]]
CHECKS: dict[str, Check] = {"conflicts": check_conflicts, "superseded": check_superseded, "changes": check_changes, "levels": check_levels, "dates": check_dates}


def run(checks: dict[str, Check], line: str, record: Record) -> list[Claim]:
    found: list[Claim] = []
    for name, look in checks.items():
        try:
            items = look(line, record)
        except Exception as problem:  # noqa: BLE001  one broken check must not take the others down, and must not pass in silence either
            items = [finding(line, (0, len(line)), INSUFFICIENT, "CHECK_FAILED", f"The '{name}' check stopped with {type(problem).__name__}. Its question is still open.", firm=False)]
        for item in items:
            item.decided_by = f"rules/{name}"
            found.append(item)
    return found


def check(line: str, record: Record) -> list[Claim]:
    """For a statement about anything at all. The other checks in this package are about a person's work or a plant's readings."""
    return run(CHECKS, line, record)
