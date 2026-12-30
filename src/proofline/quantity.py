"""Numbers with the thing they count.

"45" is never compared with "45". A quantity is a value, a dimension and the noun it counts,
so 45 executions and 45 scenarios are different facts.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from .text import STOP, concept, sentences, stem, tokens

SMALL = {w: i for i, w in enumerate(
    ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"])}
TENS = {w: 10 * i for i, w in enumerate(["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2)}
SCALE = {"hundred": 100, "thousand": 1_000, "million": 1_000_000}
WORDS = "|".join(sorted([*SMALL, *TENS], key=len, reverse=True))

# unit -> (dimension, factor to the base unit)
UNITS: dict[str, tuple[str, float]] = {}
for _names, _dim, _factor in [
    ("ms millisecond milliseconds", "time", 0.001), ("s sec secs second seconds", "time", 1),
    ("min mins minute minutes", "time", 60), ("h hr hrs hour hours", "time", 3600),
    ("day days", "time", 86_400), ("week weeks", "time", 604_800),
    ("month months", "calendar", 1), ("year years", "calendar", 12),
    ("kb", "bytes", 1e3), ("mb", "bytes", 1e6), ("gb", "bytes", 1e9), ("tb", "bytes", 1e12),
    ("bar", "pressure", 100_000), ("kpa", "pressure", 1_000), ("mpa", "pressure", 1_000_000), ("psi", "pressure", 6_894.757),
    ("degc °c", "temperature", 1), ("mm", "length", 0.001), ("cm", "length", 0.01),
    ("t/h", "massflow", 1), ("nm3/h", "gasflow", 1),
    ("usd dollar dollars", "usd", 1), ("inr rupee rupees", "inr", 1), ("eur euro euros", "eur", 1), ("gbp", "gbp", 1),
]:
    for _name in _names.split():
        UNITS[_name] = (_dim, _factor)
CURRENCY = {"$": "usd", "₹": "inr", "€": "eur", "£": "gbp"}
MONEY = {"usd", "inr", "eur", "gbp"}

UNIT_PATTERN = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))
NUMBER = re.compile(
    rf"(?P<cur>[$₹€£])?(?<![\w.-])(?:(?P<digits>\d+(?:,\d{{3}})*(?:\.\d+)?)(?P<k>k\b)?|(?P<words>\b(?:{WORDS})(?:[ -](?:{WORDS}|hundred|thousand|million))*\b))",
    re.I)
AFTER = re.compile(rf"\s*[- ]?\s*(?:(?:additional|further|more|extra|full|whole|consecutive|straight)\s+)?(?P<unit>%|percentage points?\b|percent\b|pp\b|(?:{UNIT_PATTERN})(?![\w/]))", re.I)
BOUND = [
    (re.compile(r"(?:at least|no fewer than|minimum of)\s*[$₹€£]?$", re.I), ">="),
    (re.compile(r"(?:more than|over|above|exceed(?:s|ed|ing)?|upwards of)\s*[$₹€£]?$", re.I), ">"),
    (re.compile(r"(?:at most|up to|no more than|maximum of)\s*[$₹€£]?$", re.I), "<="),
    (re.compile(r"(?:less than|fewer than|under|below|within)\s*[$₹€£]?$", re.I), "<"),
]
NOUN_STOP = STOP | set(["was", "were", "is", "are", "containing", "contained", "raised", "using", "used", "among", "served", "serves", "sent", "opened", "ran", "fixed", "total", "long", "each", "apiece", "altogether", "including", "named", "called", "today", "who", "whose", "times", "time", "later", "earlier", "ago", "old"])
PEOPLE = {stem(w) for w in ["people", "person", "engineer", "member", "developer", "contributor", "teammate", "colleague"]}


@dataclass(frozen=True)
class Quantity:
    value: float
    dimension: str            # "count", "percent", "points", "time", "calendar", "usd", ...
    noun: str = ""            # head noun stem for counts
    nouns: tuple[str, ...] = ()
    bound: str = "="
    start: int = -1
    end: int = -1
    text: str = ""
    sentence: str = ""
    source: str = ""
    rate: str = ""            # "month", "year", "week"
    derivation: str = ""      # human-readable arithmetic, empty when read directly
    low: float | None = None  # set on both ends of "between 60% and 85%"
    high: float | None = None

    @property
    def shown(self) -> str:
        return self.text or f"{self.value:g}"


def number_from_words(phrase: str) -> float:
    total, current = 0, 0
    for word in re.split(r"[ -]", phrase.lower()):
        if word in SCALE:
            current = max(current, 1) * SCALE[word]
            if word != "hundred":
                total, current = total + current, 0
        else:
            current += SMALL.get(word, TENS.get(word, 0))
    return float(total + current)


def _noun_phrase(text: str, at: int, sentence_end: int) -> list[str]:
    words, cursor = [], at
    for token in tokens(text[at:sentence_end]):
        gap = text[cursor:at + token.start]
        if re.search(r"[,.;:()!?]", gap) or token.low in NOUN_STOP or token.text[0].isdigit() or token.low in SMALL:
            break
        words.append(token.text)
        cursor = at + token.end
        if token.low.endswith(("'s", "s'")) or text[cursor:cursor + 1] in "'’" and text[cursor:cursor + 1]:
            break
        if len(words) == 5:
            break
    return words


def _head(words: list[str]) -> str:
    """Last plural word if there is one, since counts above one take a plural noun."""
    for word in reversed(words):
        if stem(word) in PEOPLE or (word.lower().endswith("s") and not word.lower().endswith(("ss", "us", "is"))):
            return stem(word)
    return stem(words[-1]) if words else ""


def _is_year(number: str, following: list[str]) -> bool:
    """2023 is a year, but "2000 users" is a count, and a count that slips past is a claim nobody checked."""
    counted = any(w.lower().endswith("s") and not w.lower().endswith(("ss", "us", "is")) or stem(w) in PEOPLE for w in following)
    return bool(re.fullmatch(r"(?:19|20)\d\d", number)) and not counted


def extract(text: str, source: str = "") -> list[Quantity]:
    found: list[Quantity] = []
    spans = sentences(text)
    for match in NUMBER.finditer(text):
        if re.match(r"\s*(?:-|:)\s*\d", text[match.end():]) and match["digits"]:
            continue  # IDs, dates and clock times are parsed elsewhere
        if re.search(r"(?:\d[-:/T]|[A-Za-z]-|\d\.)$", text[:match.start()]) or re.match(r"[-:T]\d|[A-Za-z]{1,2}\d", text[match.end():]):
            continue
        s_start, s_end = next(((a, b) for a, b in spans if a <= match.start() < b), (0, len(text)))
        sentence = text[s_start:s_end]
        if match["digits"]:
            value = float(match["digits"].replace(",", "").rstrip("."))
            if match["k"]:
                value *= 1000
        else:
            value = number_from_words(match["words"])
        end, before = match.end(), text[max(0, match.start() - 24):match.start()]
        bound = next((sign for pattern, sign in BOUND if pattern.search(before)), "=")
        base = {"start": match.start(), "sentence": sentence, "source": source, "bound": bound}
        unit = AFTER.match(text, end)
        if match["cur"]:
            quantity = Quantity(value, CURRENCY[match["cur"]], **base)
        elif re.search(r"\b(USD|INR|EUR|GBP)\s*$", before):
            quantity = Quantity(value, re.search(r"\b(USD|INR|EUR|GBP)\s*$", before)[1].lower(), **base)
        elif unit:
            end, name = unit.end(), unit["unit"].lower()
            if name.startswith("percentage") or name == "pp":
                quantity = Quantity(value, "points", **base)
            elif name in ("%", "percent"):
                quantity = Quantity(value, "percent", nouns=tuple(stem(w) for w in _noun_phrase(text, end, s_end)), **base)
            else:
                dimension, factor = UNITS[name]
                quantity = Quantity(value * factor, dimension, nouns=tuple(stem(w) for w in _noun_phrase(text, end, s_end)), **base)
        elif re.match(r"\s*times\b", text[end:], re.I):
            quantity = Quantity(value, "times", **base)
        elif _is_year(match.group(), _noun_phrase(text, end, s_end)) or re.search(
                r"\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s*$", before
                ) or re.match(r"\s*(?:January|February|March|April|May|June|July|August|September|October|November|December)\b", text[end:]):
            continue  # calendar dates
        else:
            words = _noun_phrase(text, end + (1 if text[end:end + 1] == "-" else 0), s_end)
            team = re.search(r"\bteam\b", sentence, re.I)
            noun = _head(words)
            if team and (re.search(r"\bteam of\s*$", before, re.I) or noun in PEOPLE or re.match(r"-person\b", text[end:])):
                noun = "team-size"
            elif noun in PEOPLE and noun != "contributor":
                noun = "person"
            quantity = Quantity(value, "count", noun=noun, nouns=tuple(stem(w) for w in words), **base)
            end = match.end()
        rate = re.match(r"\s*(?:per|a|each|every)\s+(month|year|week|day)\b", text[end:], re.I)
        quantity = replace(quantity, end=end, text=text[match.start():end].strip(), rate=rate[1].lower() if rate else "")
        found.append(quantity)
    for phrase, value, dimension in ((r"\bhalf an hour\b", 1800, "time"), (r"\b(?:over|more than) a year\b", 12, "calendar"),
                                     (r"\bone year\b(?!s)", 12, "calendar")):
        for match in re.finditer(phrase, text, re.I):
            if any(q.start < match.end() and match.start() < q.end for q in found):
                continue
            bound = ">" if match.group().lower().startswith(("over", "more")) else "="
            found.append(Quantity(value, dimension, bound=bound, start=match.start(), end=match.end(), text=match.group(),
                                  sentence=text, source=source))
    return _pairs(sorted(found, key=lambda q: q.start), text)


def _pairs(found: list[Quantity], text: str) -> list[Quantity]:
    """"40 to 10 minutes" shares one unit, and "between 60% and 85%" is a range rather than two facts."""
    for i in range(len(found) - 1):
        a, b = found[i], found[i + 1]
        if not re.fullmatch(r"\s*(?:to|and|or|-|–)\s*", text[a.end:b.start]):
            continue
        if a.dimension == "count" and not a.noun and b.dimension not in ("count", "times") and leading_number(b):
            found[i] = a = replace(a, dimension=b.dimension, value=a.value * b.value / leading_number(b))
        if a.dimension == b.dimension and re.search(r"\bbetween\s*$", text[:a.start], re.I):
            low, high = sorted((a.value, b.value))
            found[i], found[i + 1] = replace(a, low=low, high=high), replace(b, low=low, high=high)
    return found


@dataclass(frozen=True)
class Change:
    """A measured move from one value to another."""
    before: Quantity
    after: Quantity
    source: str
    start: int
    end: int

    @property
    def relative(self) -> float:
        return (self.after.value - self.before.value) / self.before.value * 100 if self.before.value else float("inf")

    @property
    def points(self) -> float:
        return self.after.value - self.before.value


def changes(text: str, source: str = "") -> list[Change]:
    found, quantities = [], extract(text, source)
    for before, after in zip(quantities, quantities[1:], strict=False):
        lead, gap = text[max(0, before.start - 8):before.start], text[before.end:after.start]
        explicit = re.search(r"\bfrom\s*$", lead) and re.fullmatch(r"[\w ]{0,20}\bto\s*", gap)
        named = before.noun == after.noun or before.dimension == after.dimension != "count"
        dated = re.fullmatch(r"[\w ]{0,14}\bin \w+ and\s*", gap)
        if before.dimension == after.dimension and (explicit or (dated and named)):
            found.append(Change(before, after, source, before.start, after.end))
    return found


def derived(quantities: list[Quantity], text: str, source: str = "") -> list[Quantity]:
    """Facts that follow by arithmetic: repeated designs, annualised rates, averages and extremes."""
    out: list[Quantity] = []
    if re.search(r"\b(?:each|every|per|apiece)\b", text, re.I):
        factors = [q for q in quantities if q.dimension in ("count", "times", "time") and q.bound == "="]
        # Only the full design counts. A partial product is a number nobody ran.
        measured = [q for q in factors if q.dimension == "time"]
        if 2 <= len(factors) <= 4 and len(measured) <= 1:
            value = 1.0
            for q in factors:
                value *= q.value
            out.append(Quantity(value, "time" if measured else "count", noun="*", source=source, sentence=text,
                                start=factors[0].start, end=factors[-1].end,
                                derivation=" x ".join(q.shown for q in factors)))
    for q in quantities:
        if q.rate == "month" and q.dimension in MONEY:
            out.append(replace(q, value=q.value * 12, rate="year", derivation=f"{q.shown} x 12 months"))
    return out


def close(a: float, b: float, tolerance: float = 0.006) -> bool:
    return abs(a - b) <= max(abs(a), abs(b), 1e-9) * tolerance


def satisfies(claimed: Quantity, actual: Quantity | float) -> bool:
    if isinstance(actual, Quantity):
        if actual.low is not None and actual.high is not None:
            if claimed.bound == "=":
                return claimed.low is not None and close(claimed.low, actual.low) and close(claimed.high or 0, actual.high)
            # A floor has to hold at the bottom of the range, a ceiling at the top.
            actual = actual.low if claimed.bound in (">", ">=") else actual.high
        else:
            actual = actual.value
    if claimed.bound == ">=":
        return actual >= claimed.value or close(actual, claimed.value)
    if claimed.bound == ">":
        return actual > claimed.value
    if claimed.bound == "<=":
        return actual <= claimed.value or close(actual, claimed.value)
    if claimed.bound == "<":
        return actual < claimed.value
    return close(actual, claimed.value)


def leading_number(q: Quantity) -> float:
    """The number as written, before unit conversion."""
    match = re.match(r"[$₹€£]?\s*(\d[\d,]*(?:\.\d+)?)", q.text)
    return float(match[1].replace(",", "")) if match else q.value


def per_unit(q: Quantity, body: str) -> bool:
    """"One project to each" states a share. The total is a product, so the share cannot refute it."""
    begins_each = re.match(r"\s*(?:each|every)\b", q.sentence, re.I)
    return bool(begins_each or re.match(r"[\w -]{0,30}?\b(?:each|per|every|apiece)\b", body[q.end:q.end + 45], re.I))


def same_noun(claimed: Quantity, actual: Quantity) -> bool:
    if not claimed.noun or not actual.noun:
        return False
    if {claimed.noun, actual.noun} == {"team-size", "person"}:
        return True
    return claimed.noun == actual.noun or concept(claimed.noun) == concept(actual.noun)
