"""Arithmetic worked out from the sources, before anyone looks at the claim.

Language models read well and count badly. These notes are added to the record as plain sentences, so the model
that judges a claim never has to calculate. `work_out` does not see the claim at all. `compare` sees which comparison
the claim makes and answers it either way, so a note is just as true when the claim is wrong.

A wrong note is worse than none, because the model believes it. Anything that needs a guess is left out.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from . import quantity as qty
from .dates import NOW_IS, WEEKDAY, gap_months, intervals, union_months
from .evidence import AMENDED
from .model import INSUFFICIENT, SUPPORTED
from .text import content, sentences

SCALES = {
    "time": [("ms", 0.001), ("seconds", 1), ("minutes", 60), ("hours", 3600), ("days", 86_400)],
    "bytes": [("KB", 1e3), ("MB", 1e6), ("GB", 1e9), ("TB", 1e12)],
    "pressure": [("kPa", 1e3), ("bar", 1e5)],
}
LIMIT = re.compile(r"\b(alert|action|spec|warning|trip) limit (?:is |of |was |set at )?(?=[\d-])", re.I)
FRACTIONS = [(100 / 3, "a third"), (50, "half"), (200 / 3, "two thirds"), (25, "a quarter"), (75, "three quarters"), (20, "a fifth")]
WHO_DID = re.compile(r"\s+(?:then |later |also |never |actually )?(?:\w{2,}ed|wrote|came|went|said|chose|made|took|got|gave|were|was|had|did)\b", re.I)   # "96 picked up": people, not things called "picked"
COMPETED = re.compile(r"\b(?:runners?|entrants?|teams?|players?|competitors?|candidates?|contestants?|participants?|entries|schools?|students?|pupils?|athletes?|racers?|swimmers?|riders?)\b", re.I)


@dataclass(frozen=True)
class Fact:
    text: str
    source: str
    start: int
    end: int


def number(value: float) -> str:
    """Four significant digits, thousands separated, never in scientific notation."""
    if abs(value) >= 1000 or value == round(value):
        return f"{value:,.0f}"
    digits = max(0, 4 - len(str(int(abs(value)))) + (0 if abs(value) >= 1 else 1))
    return f"{value:.{digits}f}".rstrip("0").rstrip(".") or "0"


def percent(share: float) -> str:
    """9,998 of 10,000 is 99.98% and not 100%."""
    for digits in (3, 4, 5, 6):
        shown = float(f"{share:.{digits}g}")
        if shown not in (0, 100) or share in (0, 100):
            break
    return f"{number(shown)}%"


def as_share(part: float, whole: float) -> str:
    """The share as calculated, and the whole number people round it to."""
    value = part / whole * 100
    rounded = int(value + 0.5)
    return percent(value) + (f", about {rounded}%" if percent(value) != f"{rounded}%" and 1 <= rounded < 100 else "")


def show(value: float, like: qty.Quantity) -> str:
    """A base-unit value in the unit its neighbour was written in."""
    if like.dimension == "count" or not like.unit:
        return number(value)
    if like.unit in qty.CURRENCY:
        return f"{like.unit}{number(value)}"
    if like.unit == "%":
        return f"{number(value)}%"
    if like.dimension in qty.MONEY:
        return f"{number(value)} {like.unit}"
    factor = qty.UNITS["".join(like.unit.lower().split())][1]
    return with_unit(number(value / factor), like.unit)


def with_unit(amount: str, unit: str) -> str:
    """"1 hour" and "2 hours"."""
    return f"{amount} {unit[:-1] if amount == '1' and unit.endswith('s') and len(unit) > 3 else unit}".strip()


def _pair(a: qty.Quantity, b: qty.Quantity) -> str:
    move = b.value - a.value
    like = a if a.amount and b.amount and abs(move) < b.value / b.amount and a.value / a.amount < b.value / b.amount else b      # 90 minutes to an hour is 30 minutes, not half an hour
    way = "an increase" if move > 0 else "a decrease"
    if a.dimension in ("temperature", "fahrenheit") or a.value <= 0 or b.value <= 0:   # twice as many degrees is not twice as hot
        size = f"{number(abs(move))} percentage points" if a.dimension == "percent" else show(abs(move), b)
        return f"From {a.shown} to {b.shown} is {'a rise' if move > 0 else 'a fall'} of {size}."
    share, left = abs(move / a.value) * 100, b.value / a.value * 100
    if a.dimension == "percent":
        return (f"From {a.shown} to {b.shown} is {number(abs(move))} percentage points {'up' if move > 0 else 'down'}, "
                f"which is a relative change of {number(share)}%.")
    part = next((f" (by {name})" for value, name in FRACTIONS if abs(value - share) < 0.4), "")
    rest = next((f", {name} of it" for value, name in FRACTIONS if abs(value - left) < 0.4), "") if move < 0 else ""
    factor = max(a.value, b.value) / min(a.value, b.value)
    times = ""
    if a.dimension == "time":
        times = f" Something that takes {b.shown} instead of {a.shown} is {number(factor)} times as {'slow' if move > 0 else 'fast'}."
    elif move > 0:
        times = f" {b.shown[0].upper()}{b.shown[1:]} is {number(factor)} times {a.shown}."
    return (f"From {a.shown} to {b.shown} is {way} of {show(abs(move), like)}, which is {number(share)}%{part}. "
            f"{b.shown[0].upper()}{b.shown[1:]} is {number(left)}% of {a.shown}{rest}.{times}")


def _series(group: list[qty.Quantity], lead: str = "") -> str:
    values, like = [q.value for q in group], group[-1]
    exact = sum(values) / len(values)
    mean = show(exact, like)
    rounded = show(float(f"{exact:.3g}"), like)
    return (f"{lead or 'The'} {len(values)} values {', '.join(q.shown for q in group)} have an average of {mean}{'' if mean == rounded else f' (about {rounded})'}, "
            f"a highest value of {show(max(values), like)} and a lowest value of {show(min(values), like)}.")


def amended(body: str) -> set[float]:
    """Values the source says were amended or withdrawn. The value that replaced one is still good."""
    marked = [re.split(r"\b(?:replaced by|corrected to|amended to|changed to)\b", body[a:b], flags=re.I)[0] for a, b in sentences(body) if AMENDED.search(body[a:b])]
    return {q.amount for part in marked for q in qty.extract(part) if q.dimension != "calendar"}


def _units(q: qty.Quantity) -> str | None:
    if not re.search(r"[^\d.,\s]", q.text) or q.loose or q.low is not None:   # "12" in "12, 15 and 18 minutes" borrows its unit, so converting it reads oddly
        return None
    if q.dimension == "time" and q.value >= 86_400:   # nobody restates days in minutes
        return None
    others = [with_unit(number(x), unit) for unit, factor in SCALES[q.dimension]
              if 0.1 <= (x := q.value / factor) < (1000 if q.dimension == "time" else 100_000) and abs(round(x, 2) - x) < 1e-9
              and not re.search(rf"\b{unit.rstrip('s')}s?\b", q.text, re.I) and qty.UNITS.get(q.unit.lower(), ("", 0))[1] != factor]
    return f"{q.shown} is the same amount as {' or '.join(others[:2])}." if others else None


COMPARISON = {">": "more than", ">=": "at least", "<": "less than", "<=": "at most", "~": "about", "~<": "just under", "~>": "just over"}


def told(q: qty.Quantity) -> str:
    """The number with its bound: "at most 20 minutes"."""
    if q.dimension == "rank":        # "fourth", "top 10"
        return q.shown
    shown = q.shown[:1].lower() + q.shown[1:] if re.match(rf"(?:{qty.WORDS}|an?|half)\b", q.shown, re.I) else q.shown         # "Two years" may stand at the start of a line
    return f"{COMPARISON[q.bound]} {shown}" if q.bound != "=" else f"exactly {shown}" if q.exact else shown


WEEKLY = re.compile(rf"\b(?:every|each) (?P<day>{WEEKDAY})\b|\b(?:daily|weekly|fortnightly|monthly|quarterly|yearly|annual|(?:every|each|once a) (?:day|week|fortnight|month|quarter|year))\b", re.I)
ON_DAYS = re.compile(rf"\b(?:on )?(?P<day>{WEEKDAY})s\b(?!['’])", re.I)
IN_LANGUAGES = re.compile(r"\blanguages\b|\b(?:bi|tri|multi)lingual\b", re.I)


def compare(claim: str, docs: dict[str, str]) -> list[Fact]:
    """The comparisons a claim makes, answered whichever way they come out: "185 KB is less than 200 KB", "640 KB is not less than 200 KB".

    A length, weight or volume is also restated in the unit of the claim: "40 mm is 4 cm"."""
    out: list[Fact] = []
    wanted = content(claim)
    if weekly := WEEKLY.search(claim):       # "on Thursdays" and "every Thursday" are the same days
        out += [Fact(f"\u201c{m.group()}\u201d means every {m['day'].capitalize()}, once a week.", source, m.start(), m.end()) for source, body in docs.items() for m in ON_DAYS.finditer(body)
                if not weekly["day"] or weekly["day"].lower() == m["day"].lower()][:2]
    if IN_LANGUAGES.search(claim):
        out += [Fact(f"{q.derivation} are {number(q.value)} languages.", source, q.start, q.end) for source, body in docs.items() if (q := qty.languages(body, source))]
    recorded = [q for source, body in docs.items() for q in qty.extract(body, source) if q.is_point and not q.loose]
    for said in qty.extract(claim):
        if said.dimension == "percent" and not any(q.dimension == "percent" for q in recorded):   # which share is meant? work out all of them
            counts = [q if not WHO_DID.match(docs[q.source], q.end) else replace(q, noun="") for q in recorded if q.dimension == "count" and q.value > 0]
            for i, x in enumerate(counts if len(counts) <= 4 else []):
                for y in counts[i + 1:]:
                    part, whole = (x, y) if x.value < y.value else (y, x)
                    # "Rang 240 donors. 96 picked up, 24 gave again": every base is shown, since the claim may use the wrong one.
                    if x.source == y.source and x.value != y.value and (not x.noun or not y.noun or qty.same_noun(x, y)):
                        out.append(Fact(f"{part.shown} of {whole.shown} is {as_share(part.value, whole.value)}.", x.source, x.start, y.end))
        if said.dimension in ("length", "mass", "volume") and said.amount:
            size = said.value / said.amount
            out += [Fact(f"{q.shown} is {show(q.value, said)}.", q.source, q.start, q.end) for q in recorded if q.dimension == said.dimension and q.amount and not qty.close(q.value / q.amount, size)][:4]
        if said.bound == "=" or said.loose:
            continue
        alike = [(source, q) for source, body in docs.items() for q in qty.extract(body, source)
                 if q.dimension == said.dimension and (q.dimension != "count" or qty.same_noun(said, q)) and (q.is_point or q.low is not None) and not q.loose
                 and (not said.rate or not q.rate or said.rate == q.rate)]
        if any(q.noun and not q.guessed for _, q in alike):        # "about 40 calls" is no question to the 5 in "missed appointments went from 12 to 5"
            alike = [(source, q) for source, q in alike if q.noun and not q.guessed or q.dimension != "count"]
        about = [(source, q) for source, q in alike if content(q.sentence) & wanted]
        for source, q in (about or (alike if len(alike) == 1 else []))[:6]:
            ranged, answer = q.low is not None, qty.relation(said, q)
            if answer == INSUFFICIENT and not ranged:        # "about 40" may or may not be more than 38, so there is nothing to note
                continue
            shown = f"{show(q.low, q)} to {show(q.high or q.low, q)}" if ranged else q.shown if q.bound == "=" else told(q)
            out.append(Fact(f"{shown} is {'' if answer == SUPPORTED else 'not '}{'always ' if ranged else ''}{COMPARISON[said.bound]} {said.shown}.", source, q.start, q.end))
    return list({f.text: f for f in reversed(out)}.values())[::-1][:6]


def _limits(body: str, found: list[qty.Quantity]) -> list[tuple[str, int, int]]:
    """"10.8 bar is above the alert limit of 9.5": only for the reading the limit belongs to."""
    out = []
    spans = sentences(body)
    written = [q for q in qty.extract(body)]
    named = []
    for m in LIMIT.finditer(body):
        value = next((q for q in written if q.start in (m.end(), m.end() - 1)), None)
        if value:
            named.append((m[1].lower(), value, next((i for i, (a, b) in enumerate(spans) if a <= m.start() < b), 0)))
    if not named:
        return []
    limits = {id(v) for _, v, _ in named}
    taken = {v.start for _, v, _ in named}
    for q in found:
        home = next((i for i, (a, b) in enumerate(spans) if a <= q.start < b), 0)
        if id(q) in limits or q.start in taken or q.dimension not in ("pressure", "temperature", "percent", "massflow", "gasflow", "length"):
            continue
        sides = []
        for name, limit, at in named:
            alone = not any(home == at for home in [next((i for i, (a, b) in enumerate(spans) if a <= p.start < b), 0) for p in found if p.start not in taken and p.dimension == q.dimension])
            near = at == home or (at == home + 1 and alone)
            if not near or limit.dimension not in ("count", q.dimension):
                continue
            size = limit.value if limit.dimension == q.dimension else limit.value * (q.value / q.amount if q.amount else 1)
            sides.append(f"{'above' if q.value > size else 'below' if q.value < size else 'exactly at'} the {name} limit of {limit.shown}")
        if sides:
            out.append((f"{q.shown} is {', '.join(sides)}.", q.start, q.end))
    return out


def _years(fewest: int, most: int) -> str:
    """"38 to 39 months" as people say it: three full years and a bit."""
    full, over = divmod(fewest, 12)
    if most % 12 == 0:
        full, over = most // 12, 0
    if not full:
        return ""
    more = "" if not over and most % 12 == 0 else f" and {over} to {over + most - fewest} months" if over else f" and at most {most - fewest} month"
    return f" That is {full} full year{'' if full == 1 else 's'}{more}."


def _period(words: str, s) -> str:
    if NOW_IS.search(words):        # "since August 2021 (it is now August 2024"
        words = f"{s.first:%B %Y} to {s.last:%B %Y}"
    if s.precision == "day" and s.days < 60:
        return f"{words} is {s.days} days, counting both ends."
    if s.precision == "year":
        years = s.last.year - s.first.year
        return f"{words} is {years} year{'' if years == 1 else 's'}, give or take one, because no months are given." if years else ""
    if s.precision == "day" or s.months < 2:
        return f"{words} is {s.months} month{'' if s.months == 1 else 's'}, counting both ends."
    return f"{words} is {s.months} months, counting both ends, or {s.months - 1} from one to the other.{_years(s.months - 1, s.months)}"


def _handed_out(body: str, factors: list[qty.Quantity]) -> tuple[str, str] | None:
    """"Two student plays, 5 shows each" as "two student plays x 5 shows" and what that adds up to: shows."""
    if len(factors) != 2 or any(f.dimension != "count" or not f.noun or f.guessed for f in factors) or not re.match(r"(?:\s+[\w'’-]+){1,3}\s+(?:(?:in|for|of|on)\s+)?(?:each|apiece)\b(?!\s+of\b)", body[factors[1].end:]):
        return None
    what = [_things(qty.noun_phrase(body, f.end, len(body))) for f in factors]
    return " x ".join(f"{told(f)} {noun}" for f, noun in zip(factors, what, strict=True)), f" {what[1]}"


def _things(phrase: list[str]) -> str:
    """The volunteers in "volunteers packed"."""
    last = max((i for i, word in enumerate(phrase) if qty._plural(word)), default=len(phrase) - 1)
    return " ".join(phrase[:last + 1])


def work_out(docs: dict[str, str]) -> list[Fact]:
    out: dict[str, Fact] = {}

    def add(text: str | None, source: str, start: int, end: int) -> None:
        if text:
            out.setdefault(text, Fact(text, source, start, end))

    for source, body in docs.items():
        found = [q for q in qty.extract(body, source) if q.is_point and q.value and not q.loose and q.low is None]
        groups: dict[tuple[str, str], list[qty.Quantity]] = {}
        for q in found:
            groups.setdefault((q.dimension, q.noun if q.dimension == "count" else ""), []).append(q)
        for (dimension, _), group in groups.items():
            if dimension in ("times", "points", "rank") or len({q.value for q in group}) == 1 or len(group) < 3 or len({q.sentence for q in group}) > 1:
                continue
            # Only a real list: "from 30 minutes to 5 minutes in 2 weeks" holds three times and no series.
            if not all(re.fullmatch(r"(?:\s|,|;|and|or|at|then|\d{1,2}:\d{2}|[-–:|])*", body[a.end:b.start]) for a, b in zip(group, group[1:], strict=False)):
                continue
            add(_series(group), source, group[0].start, group[-1].end)
            gone = amended(body)
            left, out_of_use = [q for q in group if q.amount not in gone], [q.shown for q in group if q.amount in gone]
            if out_of_use and len(left) > 1:
                add(_series(left, f"Leaving out {' and '.join(out_of_use)}, which the source marks as amended, the"), source, group[0].start, group[-1].end)
        for move in qty.changes(body, source):   # only where the source describes a change: a median and a maximum are not a trend
            if move.before.value and move.after.value:
                add(_pair(move.before, move.after), source, move.start, move.end)
        for early, late, up in qty.ranks(body):
            add(f"{early.group().capitalize()} before and {late.group()} after that is {'a rise' if up > 0 else 'a fall'} from {early.group()} to {late.group()}, by {abs(up)} place{'' if abs(up) == 1 else 's'}.",
                source, min(early.start(), late.start()), max(early.end(), late.end()))
        for q in qty.derived(found, body, source):
            after = next((f for f in found if f.start >= q.start), None)
            counted = _things(qty.noun_phrase(body, after.end, len(body))) if after else ""
            if q.dimension == "percent":
                if not q.derivation.lower().startswith(("1 ", "one ")):   # "one of six developers" is not a share of anything
                    add(f"{q.derivation} is {as_share(q.value, 100)}.", source, q.start, q.end)
            elif q.derivation.endswith("of us"):
                add(f"{q.derivation[0].upper()}{q.derivation[1:]} means the applicant and {number(q.value - 1)} other{'' if q.value == 2 else 's'}.", source, q.start, q.end)
            elif q.derivation.endswith("less the applicant") or q.noun == "language":
                continue
            elif q.noun == "team-size":
                add(f"{q.derivation[0].upper()}{q.derivation[1:]} are {number(q.value)} people.", source, q.start, q.end)
            elif " a " in q.derivation and " x " in q.derivation:
                how_much = show(q.value, q) if q.dimension != "count" else f"{number(q.value)} {counted}".strip()
                add(f"{q.derivation.replace(' x ', ' for ')} is {how_much}{f' a {q.rate}' if q.rate else ''}.", source, q.start, q.end)
            elif q.rate == "year":
                add(f"{q.derivation} is {show(q.value, q)} a year.", source, q.start, q.end)
            elif q.dimension != "count":
                add(f"{q.derivation} is {show(q.value, q)} in total.", source, q.start, q.end)
            elif q.noun != "*":
                last = next((f for f in reversed(found) if f.end == q.end), None)
                add(f"{q.derivation} is {number(q.value)} {' '.join(qty.noun_phrase(body, q.end, len(body))) if last else ''}".strip() + ".", source, q.start, q.end)
            else:
                shown, of_what = _handed_out(body, [f for f in found if q.start <= f.start < q.end]) or (q.derivation, "")
                add(f"{shown} is {number(q.value)}{of_what} in total. That counts every repeat. There are still only {told(after) if after else ''} {counted or 'items'}.", source, q.start, q.end)
        for text, start, end in _limits(body, found):
            add(text, source, start, end)
        for q in found:
            if q.dimension in SCALES:
                add(_units(q), source, q.start, q.end)
            field = re.match(r"\s*(?:place\s+|prize\s+)?(?:out\s+)?of\s+(?:the\s+)?", body[q.end:]) if q.dimension == "rank" else None
            size = next((f for f in found if field and f.start == q.end + field.end() and f.dimension == "count"), None)
            if size and size.value >= q.value and COMPETED.search(body[size.end:size.end + 40]):
                share = q.value / size.value * 100
                wider = next((f" That is also within the top {r}%." for r in (1, 5, 10, 20, 25, 50) if share < r), "")
                add(f"{q.shown[0].upper()}{q.shown[1:]} of {size.shown} is within the top {percent(share)}.{wider}", source, q.start, q.end)
    everything = [q for source, body in docs.items() for q in qty.extract(body, source)]
    for q in qty.totals(everything):
        first = next((f for f in everything if f.source == q.source and f.start == q.start), None)
        if first is None:
            continue
        what = " ".join(qty.noun_phrase(docs[q.source], first.end, len(docs[q.source]))) if q.dimension == "count" else ""
        whole = f"{number(q.value)} {what}".strip() if q.dimension == "count" else show(q.value, first)
        add(f"{q.derivation} is {whole} together, if nothing is counted twice.", q.source, q.start, q.end)
    spans = [s for source, body in docs.items() for s in intervals(body, source)]
    for s in spans:
        add(_period(docs[s.source][s.start:s.end], s), s.source, s.start, s.end)
    if len(spans) > 1 and all(s.precision != "year" for s in spans):
        total = union_months(spans)
        shared, gap = sum(s.months for s in spans) - total, gap_months(spans)
        overlap = f"They overlap for {shared} months, and a month that overlaps counts once." if shared > 0 else "They do not overlap."
        if shared > 0 and len(spans) > 2:
            overlap = "Some of them overlap, and a month that overlaps counts once."
        between = f" Between them is a gap of {gap} months." if gap and len(spans) == 2 else f" The gaps between them add up to {gap} months." if gap else ""
        add(f"Together the dated periods cover {total} different months. {overlap}{between}", spans[0].source, spans[0].start, spans[0].end)
    return list(out.values())
