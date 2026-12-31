"""Numbers with the thing they count.

"45" is never compared with "45". A quantity is a value, a dimension and the noun it counts,
so 45 executions and 45 scenarios are different facts.

A number that cannot be read with confidence is left out. Everything built on this module may stay silent, and
silence costs a second look, while a misread number accuses somebody of lying.
"""
from __future__ import annotations

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from decimal import Decimal

from . import bounds
from .dates import MONTH, MONTHS, WEEKDAY
from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED
from .text import STOP, WORD, concept, sentence_at, sentences, stem, tokens

SMALL = {w: i for i, w in enumerate(
    ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"])}
TENS = {w: 10 * i for i, w in enumerate(["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"], 2)}
SCALE = {"hundred": 1e2, "dozen": 12, "thousand": 1e3, "lakh": 1e5, "million": 1e6, "crore": 1e7, "billion": 1e9}
SUFFIX = {"k": 1e3, "K": 1e3, "M": 1e6, "mn": 1e6, "bn": 1e9, "B": 1e9}   # a small "m" may be metres or minutes, so it only counts after a currency sign
WORDS = "|".join(sorted([*SMALL, *TENS], key=len, reverse=True))

# unit -> (dimension, factor to the base unit)
UNITS: dict[str, tuple[str, float]] = {}
for _names, _dim, _factor in [
    ("ms msec millisecond milliseconds", "time", 0.001), ("s sec secs second seconds", "time", 1),
    ("min mins minute minutes", "time", 60), ("h hr hrs hour hours", "time", 3600),
    ("day days", "time", 86_400), ("week weeks", "time", 604_800),
    ("month months", "calendar", 1), ("year years yr yrs", "calendar", 12),
    ("kb", "bytes", 1e3), ("mb", "bytes", 1e6), ("gb", "bytes", 1e9), ("tb", "bytes", 1e12),
    ("bar", "pressure", 100_000), ("kpa", "pressure", 1_000), ("mpa", "pressure", 1_000_000), ("psi", "pressure", 6_894.757),
    ("degc °c", "temperature", 1), ("degf °f", "fahrenheit", 1),
    ("mm", "length", 0.001), ("cm", "length", 0.01), ("metre metres meter meters", "length", 1), ("km kilometre kilometres kilometer kilometers", "length", 1000),
    ("mile miles", "length", 1609.344), ("foot feet ft", "length", 0.3048), ("inch inches", "length", 0.0254), ("g gram grams", "mass", 0.001), ("kg kilo kilos kilogram kilograms", "mass", 1), ("tonne tonnes", "mass", 1000),
    ("ml", "volume", 0.001), ("litre litres liter liters", "volume", 1),
    ("t/h", "massflow", 1), ("nm3/h", "gasflow", 1),
    ("usd dollar dollars", "usd", 1), ("inr rupee rupees", "inr", 1), ("eur euro euros", "eur", 1), ("gbp", "gbp", 1),
]:
    for _name in _names.split():
        UNITS[_name] = (_dim, _factor)
CURRENCY = {"$": "usd", "₹": "inr", "€": "eur", "£": "gbp"}
MONEY = {"usd", "inr", "eur", "gbp"}
UNIT_PATTERN = "|".join(re.escape(u) for u in sorted(UNITS, key=len, reverse=True))

DIGITS = re.compile(
    r"(?P<digits>\d{1,3}(?:(?:,\d{3})+|(?:,\d{2})+,\d{3})(?:\.\d+)?|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?![\d.,]*\d)(?=\s+[a-z])|\d+(?:\.\d+)?|\.\d+)"
    r"(?P<scale>(?:k|K|M|mn|bn|B)\b|\s?(?i:(?:thousand|lakh|million|crore|billion)s?)\b)?")
AND_A_HALF = re.compile(r"\s+and\s+a\s+half\b", re.I)
AFTER = re.compile(rf"\s*[- ]?\s*(?:(?:additional|further|more|extra|full|whole|consecutive|straight)\s+)?(?P<unit>%|percentage points?\b|per\s?cent\b|pp\b|(?:{UNIT_PATTERN})(?![\w/]))", re.I)
PLUS = re.compile(r"\+(?!\d)")
SUFFIX_BOUND = [(re.compile(rf"[^.;,]{{0,24}}?\b{words}\b", re.I), sign) for words, sign in [
    (r"or (?:more|above|over|higher|longer|greater|older)|and (?:above|over|up|older|upwards)", ">="),
    (r"or (?:less|fewer|under|below|lower|shorter|younger)|and (?:under|below|younger)|at (?:the )?most|max(?:imum)?|tops", "<=")]]
NOT_A_BOUND = re.compile(r"\b(?:t(?:ook|ake|aken|akes|aking)|hand(?:ed|ing)?|carried|turn(?:ed)?|switched|moved|won)\s+over\s*$|\bover the\s*$", re.I)
UNDER_A_PERSON = re.compile(r"\b(?:work|studi|train|serv|play|coach|apprentic)\w*\s+(?:for \w+ )?under\s*$", re.I)      # "worked under two head chefs", but not "trained under 40 volunteers"
LEADERS = re.compile(r"[ -](?:[\w'’-]+ ){0,3}?(?:chefs?|professors?|teachers?|tutors?|coach(?:es)?|trainers?|managers?|directors?|commanders?|supervisors?|captains?|conductors?|mentors?|masters?|boss(?:es)?|leads?|leaders?|heads?|"
                     r"editors?|surgeons?|consultants?|sergeants?|officers?|judges?|principals?|foremen|partners?|doctors?|instructors?|presidents?|chairs?|producers?|architects?)\b", re.I)
TOOK_OVER = re.compile(r"\bt(?:ook|akes?|aken|aking)\s+over\s*$", re.I)
BOUND = [(re.compile(rf"(?:{words})\s*(?:(?:the|an?|US|U\.S\.|AU|CA|NZ|HK)\s*)*[$₹€£]?$", re.I), sign) for words, sign in [
    (r"\b(?:no|not|never) (?:more than|over|above|exceed(?:ed|ing)?|longer than|later than)|\bnot exceed(?:ing)?|\bat (?:the )?most|\bup to|\bmaximum of|<=|≤|\bwithin", "<="),
    (r"\b(?:no|not|never) (?:fewer|less) than|\b(?:not|never) (?:below|under)|\bat (?:the very )?least|\bminimum of|>=|≥", ">="),
    (r"\b(?:just|slightly|a little|a bit) (?:over|above|more than|past)", "~>"),
    (r"\bnearly|\balmost|\bclose to|\bnot quite|\bjust (?:under|short of|below)|\bapproaching", "~<"),
    (r"\babout|\baround|\broughly|\bapproximately|\bapprox\.?|\bcirca|\bsome|\bor so|~", "~"),
    (r"\b(?:more|higher|greater|bigger|larger|longer|older|taller|heavier|wider|deeper) tha[nt]|\bover|\babove|\bexceed(?:s|ed|ing)?|\bupwards of|\bpast|>", ">"),
    (r"\b(?:less|fewer|lower|smaller|shorter|younger|cheaper|lighter) tha[nt]|\bunder|\bbelow|\binside|<", "<"),
]]
EXACTLY = re.compile(r"\b(?:exactly|precisely)\s+$", re.I)
ROUGHLY = {"~": (1, 1), "~<": (1, 0), "~>": (0, 1)}   # "about", "nearly" and "just over": do they reach below the number, and above it?
NOUN_STOP = STOP | set(["was", "were", "is", "are", "containing", "contained", "raised", "using", "used", "among", "served", "serves", "sent", "opened", "ran", "fixed", "total", "long", "each", "apiece", "altogether", "including", "named", "called", "today", "who", "whose", "times", "time", "later", "earlier", "ago", "old", "or", "tops", "came", "went", "took", "had", "wrote", "made"])
FRACTIONS = {"half": 50, "a third": 100 / 3, "one third": 100 / 3, "two thirds": 200 / 3, "a quarter": 25, "one quarter": 25, "three quarters": 75, "a fifth": 20, "a tenth": 10}
# "By a third" is a share. "By a third party" is not, so a word that could be the noun ends the match.
FRACTION = re.compile(r"\b(?:by|(?P<to>to)) (?:(?:about|almost|nearly|roughly|more than|over|at least|just over|just under) )?(?P<part>"
                      + "|".join(FRACTIONS) + r")\b(?=\s*(?:[.,;:!?)]|$)|\s+(?:of|in|within|over|after|since|on|and|but|compared|from|to|during|across|between|while|when|with|for|by|through|per)\b)(?(to)(?=\s+of\b))", re.I)
RATE = re.compile(r"\s*(?:(?:per|an?|each|every)\s+(?P<period>second|minute|hour|day|week|month|year|annum)|(?P<adverb>hourly|daily|weekly|monthly|yearly|annually)|(?<=\S)/\s?(?P<slash>second|sec|minute|min|hour|hr|day|week|month|year))\b", re.I)
PERIOD = {"sec": "second", "min": "minute", "hr": "hour", "hourly": "hour", "daily": "day", "weekly": "week", "monthly": "month", "yearly": "year", "annually": "year", "annual": "year", "annum": "year"}
FRONTED = re.compile(r"\s*(?:each|every|per)\s+(second|minute|hour|day|week|month|year)\b", re.I)
# "3 in 100" is a share. "3 in 12 minutes" is not, so the second number has to be one that shares are told in.
OUT_OF = {"3": 3, "4": 4, "5": 5, "10": 10, "20": 20, "50": 50, "100": 100, "1000": 1000, "1,000": 1000, "10,000": 10_000, "three": 3, "four": 4, "five": 5, "ten": 10, "twenty": 20, "fifty": 50,
          "a hundred": 100, "one hundred": 100, "a thousand": 1000, "one thousand": 1000}
ONE_IN = re.compile(rf"(?<![\d.,/£$€-])(?<!\bof )\b(?P<part>\d+|{WORDS})\s+in\s+(?:every\s+)?(?P<whole>{'|'.join(sorted(OUT_OF, key=len, reverse=True))})\b(?![.,]?\d|[-–/]|\s*%)(?!\s+(?:{UNIT_PATTERN})\b)", re.I)
RANKS = {w: i for i, w in enumerate(["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth"], 1)}
_RANK = rf"(?:\d+(?:st|nd|rd|th)|{'|'.join(RANKS)})"
RANK = re.compile(rf"\b(?:came|rank(?:ed|s)?|placed|places|finished|finishing|placing|position(?:ed)?)\s+(?:in\s+)?(?:joint\s+)?(?P<a>{_RANK})\b(?!\s+(?:in the year|year|half|phase|stage|draft|course|part|term|semester))"
                  rf"|\b(?P<b>{_RANK})(?=\s+(?:place|prize)\b)(?<!the first)|\b(?P<c>{_RANK})(?=\s+out of\s+(?:the\s+)?\d|\s+(?:out\s+)?of\s+(?:the\s+)?(?:\d+|{WORDS})(?:\s+(?:teams?|clubs?|schools?|players?|runners?|riders?|entries|entrants|competitors|contestants|participants|candidates)\b|\s*(?:[.,;)]|$|(?:in|last|this|at|on)\b)))", re.I)
# "Finished in the top 10" is a place no lower than tenth. "Our top three priorities" is a count.
TOP = re.compile(rf"\btop[- ](?P<n>\d{{1,3}}|{WORDS})\b(?=\s*(?:[.,;:!?)]|$)|\s+(?:of|in|at|on|nationally|worldwide|overall|finish\w*|places?|spots?|rankings?|singles?|songs?|hits?|albums?)\b)", re.I)
PEOPLE = {stem(w) for w in ["people", "person", "engineer", "member", "developer", "contributor", "teammate", "colleague"]}
OTHERS = re.compile(rf"\bwith (?P<n>\d+|{WORDS}) (?:others|(?:other )?(?:classmates|colleagues|teammates|friends|coworkers|co-workers)|other (?:people|students|engineers|developers|volunteers|interns|members|"
                    r"nurses|carers|drivers|cooks|teachers|designers|analysts|researchers|players|musicians|singers|actors|parents|staff|trainees|apprentices))\b", re.I)

# Digits that name something instead of counting it. They are blanked before anything is read.
SKILL_WITH_VERSION = r"(?:Python|Java|JavaScript|ECMAScript|C|HTML|CSS|PHP|Ruby|Node|React|Angular|Vue|Django|Rails|Windows|macOS|iOS|Android|Ubuntu|WCAG|PostgreSQL|Postgres|MySQL|Excel|Office|Unity|Photoshop|GPT|USB|HTTP|TLS|ISO|BS|RFC|Section|Article)"
LABELLED = (r"version|grade|level|ward|room|unit|class|phase|chapter|boiler|reactor|step|page|type|tier|gate|line|platform|zone|block|floor|building|route|bus|module|key stage|season|episode|issue|volume|"
            r"rule|form|table|figure|band|category|bay|dock|shed|barn|field|plot|station|channel|formula|number|no\.|article|section|terminal|pier|court|lane|year|week|day|month|quarter|part|stage|set|round|act|scene")
NAMES = re.compile("|".join([
    r"\+\d[\d ()-]{6,}\d", r"\b0\d{2,4}[ -]\d{3,4}[ -]?\d{3,4}\b", r"\b\d{3}[ -]\d{3}[ -]\d{4}\b",                       # telephone numbers
    r"\b\d{4}-\d\d(?:-\d\d)?(?:T[\d:.]+(?:Z|[+-]\d\d:?\d\d)?)?\b", r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",                        # dates
    r"\b\d{1,2}[:.]\d\d\s?(?:am|pm)\b", r"\b\d{1,2}:\d\d(?::\d\d)?\b", r"\b\d{1,2}\s?(?:am|pm|a\.m\.|p\.m\.)(?![\w.])", r"\b\d{1,2} o['’]clock\b",
    rf"\b\d{{1,2}}(?:st|nd|rd|th)?\s+(?:of\s+)?(?i:{MONTH})\b\.?(?:\s+\d{{4}}\b)?",
    rf"\b(?i:{MONTH})\b\.?\s+\d{{1,2}}(?:st|nd|rd|th)?\b(?:,?\s+\d{{4}}\b|(?![.,]\d)(?=\s*(?:[.,;:)–-]|$)|\s+(?:and|to|at|in|on|until|till|for|with|from|was|is|after|before|the|we|I|they|he|she|it)\b))",
    r"\b(?:1[5-9]|20)\d\ds\b", r"['’]\d0s\b", r"\b[vV]\d+(?:\.\d+)*\b", r"\b\d+(?:\.\d+){2,}\b", r"#\d+\b", r"\b\d+[DG]\b", r"\b\d+(?:\.\d+)?/\d+(?:\.\d+)?\b",
    r"\b[48]K\b(?=\s+(?:video|footage|monitor|display|screen|resolution|tv|camera|film|edit|content|stream|image|project)|\s*[.,;)]|\s*$)",
    r"\b(?:under|over|U)[- ]?\d{1,2}s?\b(?=\s+(?:\w+\s+)?(?:team|side|squad|league|football|rugby|cricket|hockey|netball|boys|girls|players|coach|group|tournament|cup)\b)",
    rf"\b{SKILL_WITH_VERSION}[ -]?\d+(?:\.\d+)*\b(?![.,]\d|\s*(?:%|per\s?cent))",
    r"\b(?i:when|since|until|till|before|after|while)\s+(?:I|he|she)\s+(?:was|turned)\s+(?:only\s+|just\s+|about\s+)?\d{1,2}(?:\s+years?\s+old)?\b(?!\s+[a-z]+s\b|\s*[%-])", r"\b(?i:at|since|from|until|before|after)\s+(?:the\s+)?age\s+(?:of\s+)?\d{1,2}\b",      # ages
    r"\bI(?:\s+am|['’]m)\s+\d{1,2}\b(?=\s*(?:[.,;:)]|$|(?:and|so|now|years?\s+old)\b))",
    rf"(?<!\beach )(?<!\bevery )(?<!\bper )(?<!\ba )(?<!\bone )(?<!\bthis )(?<!\blast )(?<!\bthat )(?<!\bthe )(?<!\bin )\b(?i:{LABELLED})s? \d+(?:\.\d+)*[a-zA-Z]?\b(?![.,]\d|\s*(?:%|per\s?cent\b|(?:{UNIT_PATTERN})\b))",
]))
AFTER_A_NAME = re.compile(r"(?:^|[^\w.!?\"“:;-])\s*(?P<word>[A-Z][\w.&'’-]*)\s$")
YEAR_LEAD = re.compile(rf"\b(?:in|since|by|during|from|until|till|of|before|after|early|late|mid|to|for|summer|spring|autumn|fall|winter|season|year|{MONTH}),?[ -]$", re.I)
OF_A_THING = re.compile(r"(?:\s+[\w'’-]+){0,3}?\s+(?:out\s+)?of\s+(?:the |our |my |all |those )?$", re.I)


@dataclass(frozen=True)
class Quantity:
    value: float
    dimension: str            # "count", "percent", "points", "time", "calendar", "rank", "usd", ...
    noun: str = ""            # head noun stem for counts
    nouns: tuple[str, ...] = ()
    bound: str = "="
    start: int = -1
    end: int = -1
    text: str = ""
    sentence: str = ""
    source: str = ""
    rate: str = ""            # "second", "minute", "hour", "day", "week", "month", "year"
    amount: float = 0.0       # the number as written, before unit conversion
    derivation: str = ""      # human-readable arithmetic, empty when read directly
    low: float | None = None  # set on both ends of "between 60% and 85%"
    high: float | None = None
    step: float = 1.0         # one unit of the last written place: 0.1 for "99.9%", 100,000 for "1.5 million"
    loose: bool = False       # "thousands of", "a couple of": good for a hint, never for a contradiction
    unit: str = ""            # as written: "minutes", "MB", "$"
    guessed: bool = False     # the noun is borrowed from elsewhere in the text, or may be another kind of word: "6 rating it negative"
    base: float = 0.0         # for a share worked out from counts: what it is a share of
    exact: bool = False       # "exactly 40", which may not stand for a rounded 41

    @property
    def shown(self) -> str:
        return self.text or f"{self.value:g}"

    @property
    def is_point(self) -> bool:
        """One value, exact or rounded, as opposed to a floor or a ceiling."""
        return self.bound == "=" or self.bound in ROUGHLY


@dataclass(frozen=True)
class _Read:
    """A number found in the text, before its unit is known."""
    value: float
    start: int
    end: int
    step: float = 1.0
    loose: bool = False
    bound: str = ""
    currency: str = ""


def number_from_words(phrase: str) -> float:
    """"twenty-five", "one hundred and fifty", "half a dozen", "two and a half million"."""
    words = [w for w in re.split(r"[ -]+", phrase.lower().strip()) if w not in ("of", "a", "an", "and")]
    total, current, seen = 0.0, 0.0, False
    for i, word in enumerate(words):
        if word in SCALE:
            current = (current if seen else 1) * SCALE[word]
            if word != "hundred":
                total, current = total + current, 0.0
            seen = True
        elif word == "half":
            current, seen = current + (0.5 if i == 0 or words[i - 1] not in SCALE else 0), True
        else:
            current, seen = current + SMALL.get(word, TENS.get(word, 0)), True
    return total + current


_W = rf"(?:{WORDS})"
_SCALES = "hundred|thousand|lakh|million|crore|billion|dozen"
SPELLED = re.compile(
    rf"\b(?:half an?\s+(?:{_SCALES})|{_W}(?:[ -]{_W})?\s+and\s+a\s+half\s+(?:{_SCALES})"
    rf"|(?:{_W}(?:[ -]{_W})?|an?(?=\s+(?:{_SCALES})\b))(?:(?:\s+(?:{_SCALES}))+(?:(?:\s+and)?\s+{_W}(?:[ -]{_W})?(?:\s+(?:thousand|million)\b)?)?)*"
    rf"|(?P<couple>a couple(?: of)?)|(?P<many>(?:hundreds|thousands|millions|dozens|scores)(?=\s+of\b)))\b", re.I)
MANY = {"hundreds": 200, "thousands": 2000, "millions": 2e6, "dozens": 24, "scores": 40}
ONE_AS_PRONOUN = re.compile(r"\b(?:no|any|every|each|this|that|which|the|another|only|last|next|new|old|first|second|other|same|right|good|better|best|original|previous|current|bigger|smaller|larger|longer|shorter)\s+$", re.I)


def _blank(text: str) -> str:
    """Telephone numbers, dates, versions and labels replaced by spaces, so offsets stay the same."""
    return NAMES.sub(lambda m: " " * len(m.group()), text)


LOOK_BACK = 80   # characters. A long document then costs time in proportion to its length
PHRASE = 160     # characters, more than the five words a noun phrase may have


def _is_label(text: str, at: int, end: int, first: set[int]) -> bool:
    """"Java 17", "Building 4": a number right after a capitalised word that does not open the sentence belongs to a name."""
    begin = max(0, at - LOOK_BACK)
    m = AFTER_A_NAME.search(text[begin:at])
    if not m or begin + m.start("word") in first or AFTER.match(text, end):
        return False
    return not re.fullmatch(rf"(?:{MONTH}|{WEEKDAY}|I|A|An|The|About|Over|Around|Some|All)\.?", m["word"], re.I)


def _read(text: str, first: set[int]) -> list[_Read]:
    """Every number in the text that counts or measures something."""
    clean, out = _blank(text), []
    for m in SPELLED.finditer(clean):
        said = m.group().lower()
        if said == "one" and (ONE_AS_PRONOUN.search(clean[max(0, m.start() - LOOK_BACK):m.start()]) or re.match(r"\s+(?:of|another|day|by one)\b(?!\s+(?:the\s+)?(?:\d|" + WORDS + "))", clean[m.end():], re.I)):
            continue
        if m["many"]:
            out.append(_Read(MANY[said], m.start(), m.end(), loose=True, bound=">="))
        elif m["couple"]:
            out.append(_Read(2, m.start(), m.end(), loose=True, bound="~"))
        else:
            value = number_from_words(said)
            scales = [SCALE[w] for w in re.findall(_SCALES, said)]
            step = min(scales) if re.search(rf"(?:{_SCALES})$", said) else 1.0
            out.append(_Read(value, m.start(), m.end(), step=step / 2 if "half" in said else step))
    for m in DIGITS.finditer(clean):
        start, end = m.start(), m.end()
        before = clean[max(0, start - LOOK_BACK):start]
        joined = re.search(r"([\d.,]+)-$", before)
        if re.search(r"[\w.,/]$", before) and not re.search(r"(?:^|[\s(])\.$", before) or re.search(r"[A-Za-z]-$", before) \
                or joined and not _range_after(clean, start - 1):
            continue   # "MP3", "2,5" and "BLR-04" are not amounts
        if re.match(r"[,.]?\d|/\d", clean[end:]) or re.match(r"\s?[-–]\s?\d", clean[end:]) and not _range_after(clean, end) or re.match(r"\s*:\s*\d", clean[end:]):
            continue
        cur = re.search(r"([$₹€£])\s?$", before)
        code = re.search(r"\b(USD|INR|EUR|GBP|Rs\.?)\s*$", before)
        after_money = re.match(r"m\b|\s(?:k|K|M|m|mn|bn)(?![\w&'’-])", clean[end:]) if (cur or code) and not m["scale"] else None   # "£5m" and "$2.3 M", but not "$2 M&M's"
        letters = after_money.group() if after_money else ""
        rest = clean[end + len(letters):]
        if re.match(r"[A-Za-z]", rest) and not re.match(rf"(?:{UNIT_PATTERN}|x|pp)(?![\w/])", rest, re.I):
            continue   # "2nd", "3D", "5S"
        if not cur and not code and _is_label(clean, start, end, first):
            continue
        digits = m["digits"]
        scale = (m["scale"] or "").strip()
        factor = {"m": 1e6, **SUFFIX}[letters.strip()] if letters else SUFFIX.get(scale, SCALE.get(scale.lower().removesuffix("s"), 1.0)) if scale else 1.0
        plain = re.sub(r"[ ,\u00a0\u202f]", "", digits)
        minus = bool(re.search(r"(?:^|[\s(:,])[-−]$", before[:len(before) - (len(cur.group()) if cur else 0)]))
        places = len(plain.split(".")[1]) if "." in plain else 0
        if len(plain) > 18:
            continue   # nobody counts that far, and sums with it would overflow
        thousands = bool(re.fullmatch(r"[1-9]\d{0,2}\.\d{3}", plain))      # "9.800 cases" is 9,800 to half of Europe
        out.append(_Read((-1 if minus else 1) * float(plain) * factor, start - 1 if minus and not cur else start - len(cur.group()) if cur else start, end + len(letters),
                         step=factor * 10 ** -places, loose=thousands, currency=CURRENCY[cur[1]] if cur else {"RS": "inr", "RS.": "inr"}.get(code[1].upper(), code[1].lower()) if code else ""))
    kept, reached = [], -1
    for read in sorted(out, key=lambda r: r.start):
        if read.start >= reached:
            kept.append(read)
        reached = max(reached, read.end)
    return kept


LINKS = "a|an|the|and|or|but|in|at|on|to|of|for|from|by|with|as|against|over|under|after|before|when|while|until|was|were|is|are|has|had"


def _range_after(text: str, end: int) -> bool:
    """"3-5 years", "10–20 users", "40-60 support tickets" and "$15–25" are ranges. "2019-2021", "12-34" and "won 1-3 in the finals" are not."""
    begin = max(0, end - LOOK_BACK)
    money, year = re.search(r"[$₹€£]\s?\d[\d.,]*$", text[begin:end]), re.search(r"\b(?:19|20)\d\d$", text[begin:end])
    between = "" if year else rf"(?:(?!(?:{LINKS})\b)[a-z-]+\s+){{0,2}}"
    return bool(re.match(rf"\s?[-–]\s?\d[\d,.]*\s*-?(?:%|(?:{UNIT_PATTERN}|{_SCALES}|k|bn|mn|people)\b|{between}[a-z]{{3,}}s\b)", text[end:], re.I) or money and re.match(r"\s?[-–]\s?[$₹€£]?\d", text[end:]))


def noun_phrase(text: str, at: int, sentence_end: int) -> list[str]:
    return _phrase(text, at, sentence_end)[0]


def _phrase(text: str, at: int, sentence_end: int) -> tuple[list[str], int]:
    clean = text[at:min(sentence_end, at + PHRASE)]
    words, length, number = _words(clean)
    if number:                      # it may belong to a name, as in "3 Java 17 projects"
        for m in NAMES.finditer(text, at, at + len(clean)):
            clean = clean[:m.start() - at] + " " * len(m.group()) + clean[m.end() - at:]
        words, length, _ = _words(clean)
    return words, at + length


def _words(text: str) -> tuple[list[str], int, bool]:
    """Up to five words that can form one phrase, how far they reach, and whether a number follows them."""
    words, reached = [], 0
    for m in WORD.finditer(text):
        word = m.group().lower().replace("’", "'")
        if re.search(r"[,.;:()!?]", text[reached:m.start()]):
            break
        if word[0].isdigit():
            return words, reached, True
        if word in NOUN_STOP or word in SMALL:
            break
        words.append(m.group())
        reached = m.end()
        if word.endswith(("'s", "s'")) or text[reached:reached + 1] in ("'", "’") or len(words) == 5:
            break
    return words, reached, bool(re.match(r"\s?\d", text[reached:]))


PLURAL = {"people", "men", "women", "children", "staff", "crew", "personnel", "police", "alumni", "sheep", "cattle", "deer", "fish", "salmon", "poultry", "aircraft", "feet", "teeth", "mice", "geese",
          "criteria", "phenomena", "data", "media", "series", "species", "offspring"}


def _plural(word: str) -> bool:
    low = word.lower()
    return low in PLURAL or stem(word) in PEOPLE or low.endswith("s") and not low.endswith(("ss", "us", "is"))


def _head(words: list[str]) -> str:
    """Last plural word if there is one, since counts above one take a plural noun."""
    return stem(next((w for w in reversed(words) if _plural(w)), words[-1])) if words else ""


def _is_year(text: str, read: _Read, following: list[str]) -> bool:
    """2023 is a year, but "2000 users" is a count, and a count that slips past is a claim nobody checked."""
    if not re.fullmatch(r"(?:1[89]|20)\d\d", text[read.start:read.end]):
        return False
    counted = any(_plural(w) for w in following)
    return not counted or bool(YEAR_LEAD.search(text[max(0, read.start - LOOK_BACK):read.start]))


def _lasts(text: str, end: int) -> bool:
    """"It took over 5 years" gives a time. "She took over 5 shops" does not."""
    unit = AFTER.match(text, end)
    return bool(unit) and UNITS.get(unit["unit"].lower(), ("",))[0] in ("time", "calendar")


def _bound(text: str, start: int, end: int) -> str:
    before = text[max(0, start - 28):start]
    if NOT_A_BOUND.search(before) and not (TOOK_OVER.search(before) and _lasts(text, end)) or UNDER_A_PERSON.search(before) and LEADERS.match(text, end):
        return "="
    if sign := next((sign for pattern, sign in BOUND if pattern.search(before)), ""):
        return sign
    if PLUS.match(text, end):
        return ">="
    return next((sign for pattern, sign in SUFFIX_BOUND if pattern.match(text, end)), "=")


def limit(text: str, q: Quantity) -> tuple[int, int] | None:
    """Where "less than two" stands: the number and the words before it that make it a limit."""
    begin = max(0, q.start - 28)
    said = next((m for pattern, _ in BOUND if (m := pattern.search(text[begin:q.start]))), None) if q.bound != "=" else None
    return (begin + said.start(), q.end) if said else None


_seen: ContextVar[dict[str, list[Quantity]] | None] = ContextVar("texts read in this check", default=None)


@contextmanager
def read_once() -> Iterator[None]:
    """A check looks at the same documents a dozen times. Inside this block each is read once, and nothing of it is kept afterwards."""
    token = _seen.set({})
    try:
        yield
    finally:
        _seen.reset(token)


def extract(text: str, source: str = "") -> list[Quantity]:
    """Every number that counts or measures something, in the order of the text."""
    seen = _seen.get()
    if seen is None:
        found = _extract(text)
    else:
        found = seen[text] if text in seen else seen.setdefault(text, _extract(text))
    return [replace(q, source=source) for q in found] if source else list(found)


def _extract(text: str) -> list[Quantity]:
    found: list[Quantity] = []
    spans = sentences(text)
    first = {a for a, _ in spans}
    written = {(a, b): text[a:b] for a, b in spans}        # one string per sentence, shared by all its numbers

    def around(at: int) -> str:
        place = sentence_at(spans, at)
        return written[place] if place else text

    special = [(m, "percent", FRACTIONS[m["part"].lower()], m.start("part"), m.end("part")) for m in FRACTION.finditer(text)]
    for m in ONE_IN.finditer(_blank(text)):
        said, whole = number_from_words(m["part"]) if not m["part"].isdigit() else float(m["part"]), OUT_OF[m["whole"].lower()]
        if 0 < said < whole:
            special.append((m, "percent", said / whole * 100, m.start(), m.end()))
    for m in RANK.finditer(text):
        name = next(n for n in ("a", "b", "c") if m[n])
        said = m[name].lower()
        special.append((m, "rank", float(RANKS.get(said) or re.match(r"\d+", said)[0]), m.start(name), m.end(name)))
    for m in TOP.finditer(text):
        place = float(m["n"]) if m["n"].isdigit() else number_from_words(m["n"])
        found.append(Quantity(place, "rank", bound="<=", start=m.start(), end=m.end(), text=m.group(), amount=place, sentence=around(m.start())))
    for _, dimension, value, start, end in special:
        found.append(Quantity(value, dimension, unit="%" if dimension == "percent" else "", start=start, end=end, text=text[start:end], amount=value,
                              sentence=around(start), bound=_bound(text, start, end) if dimension == "percent" else "="))
    taken = {i for q in found for i in range(q.start, q.end)}      # characters that already belong to a quantity
    teams: dict[int, bool] = {}
    for read in _read(text, first):
        if read.start in taken:
            continue
        s_start, s_end = sentence_at(spans, read.start) or (0, len(text))
        sentence, value, end, step = around(read.start), read.value, read.end, read.step
        if (half := AND_A_HALF.match(text, end)) and step == 1:
            value, end, step = value + 0.5, half.end(), 0.5
        before = text[max(0, read.start - 24):read.start]
        base = {"start": read.start, "sentence": sentence, "bound": read.bound or _bound(text, read.start, end), "amount": value, "loose": read.loose, "step": step, "exact": bool(EXACTLY.search(before))}
        after = end + (1 if PLUS.match(text, end) else 0)
        unit, phrase_end = AFTER.match(text, after), after
        if unit and unit["unit"].lower() == "bar" and re.match(r"\s+(?!and\b|or\b|at\b|on\b|in\b|to\b|for\b|after\b|before\b|above\b|below\b|when\b|while\b|with\b|from\b|gauge\b|absolute\b|by\b|during\b|is\b|was\b|yesterday\b|today\b)[a-z]{3,}", text[unit.end():]):
            unit = None   # "6 bar staff"
        if unit and unit["unit"] == "S":
            continue      # "5S audits"
        if unit and unit["unit"].lower() == "second" and re.match(r"[- ](?:year|hand|class|language|half|floor|round|team|place|edition|grade|prize)", text[unit.end():], re.I):
            unit = None   # "two second-year students"
        if read.currency:
            sign = text[read.start:read.start + 1]
            quantity = Quantity(value, read.currency, unit=sign if sign in CURRENCY else read.currency.upper(), **base)
        elif unit:
            end, name = unit.end(), re.sub(r"\s", "", unit["unit"].lower())
            if name.startswith("percentagepoint") or name == "pp":
                quantity = Quantity(value, "points", **base)
            elif name in ("%", "percent"):
                quantity = Quantity(value, "percent", unit="%", nouns=tuple(stem(w) for w in noun_phrase(text, end, s_end)), **base)
            else:
                dimension, factor = UNITS[name]
                if base["bound"] == ">" and dimension in ("time", "calendar") and re.search(r"\bover\s*$", before, re.I):
                    base["bound"] = ">="   # "over six months" also means "during six months"
                base["step"] = step * factor
                quantity = Quantity(value * factor, dimension, unit=unit["unit"], nouns=tuple(stem(w) for w in noun_phrase(text, end, s_end)), **base)
        elif times := re.match(r"\s*(?:times\b|x\b(?!\s*\d))", text[after:], re.I):
            end = after + times.end()
            quantity = Quantity(value, "times", **base)
        elif re.match(r"\s*points?\b", text[after:], re.I) and re.search(r"\bby\s+(?:about |nearly |over |almost )?$", before, re.I):
            quantity = Quantity(value, "points", **base)
        elif _is_year(text, read, noun_phrase(text, after, s_end)):
            continue
        else:
            more = re.match(r"\s+or\s+(?:more|fewer|less)\b", text[after:], re.I)   # "100 or more tests"
            words, phrase_end = _phrase(text, after + (more.end() if more else 1 if text[after:after + 1] == "-" else 0), s_end)
            if s_start not in teams:
                teams[s_start] = bool(re.search(r"\bteam\b", sentence, re.I))
            noun = _head(words)
            if teams[s_start] and (re.search(r"\bteam of\s*$", before, re.I) or noun in PEOPLE or re.match(r"-person\b", text[after:])):
                noun = "team-size"
            elif noun in PEOPLE and noun != "contributor":
                noun = "person"
            quantity = Quantity(value, "count", noun=noun, nouns=tuple(stem(w) for w in words), guessed=value > 1 and noun != "team-size" and not any(map(_plural, words)), **base)
        rate = RATE.match(text, end) or RATE.match(text, phrase_end)
        lead = re.search(r"\b(hourly|daily|weekly|monthly|yearly|annual)\s+(?:[\w-]+\s+){0,2}(?:of\s+)?(?:about |around |over |under |nearly )?$", text[max(s_start, read.start - LOOK_BACK):read.start], re.I)
        inside = next((PERIOD[w] for w in quantity.nouns if w in PERIOD), "")   # "45 weekly orders"
        fronted = FRONTED.match(sentence)
        period = (rate["period"] or rate["slash"] or PERIOD[rate["adverb"].lower()]).lower() if rate else PERIOD[lead[1].lower()] if lead else inside or (fronted[1].lower() if fronted else "")
        found.append(replace(quantity, end=end, text=text[read.start:end].strip(), rate="" if quantity.dimension == "calendar" and not rate else PERIOD.get(period, period)))
        taken.update(range(read.start, end))
    for match in re.finditer(r"\b(?:an?|one)\s+(?P<unit>hour|day|week|month|year)\s+and\s+a\s+half\b|\bhalf an (?P<half>hour)\b"
                             r"|\b(?P<over>over|more than) a year\b|\bone (?P<one>year)\b(?!s)|" + AN_HOUR, text, re.I):
        whole = "an" if match["an"] else "less" if match["less"] else 0
        start, end = match.span(whole)
        if not taken.isdisjoint(range(start, end)):
            continue
        name = (match["unit"] or match["half"] or match["one"] or match["hour"] or match["hour2"] or "year").lower()
        dimension, factor = UNITS[name]
        amount = 1.5 if match["unit"] else 0.5 if match["half"] else 1
        found.append(Quantity(amount * factor, dimension, unit=f"{name}s", bound=">" if match["over"] else "=", start=start, end=end, text=text[start:end],
                              sentence=around(start), amount=amount, step=factor / 2))
    return _named(_same_unit(_pairs(_compound(sorted(found, key=lambda q: q.start), text), text), text), text)


# --- one thing told twice, in the past and then in the present ----------------------------------------------------------

PAST_OF = {"is": "was", "are": "were", "has": "had", "have": "had", "take": "took", "cost": "cost", "lose": "lost", "run": "ran", "hold": "held", "keep": "kept", "pay": "paid", "spend": "spent", "sell": "sold",
           "make": "made", "get": "got", "stand": "stood", "go": "went", "give": "gave", "eat": "ate", "throw": "threw", "drink": "drank", "come": "came", "sit": "sat", "burn": "burnt", "lie": "lay", "write": "wrote", "send": "sent"}
SINCE_THEN = re.compile(r"\b(?:since|with|without|after|now|today|thanks to|because|once|currently|nowadays|these days)\b", re.I)
IT_NOW = re.compile(r"(?:\b(?:it|they|this|that|we|I|he|she)\s+|\b(?:it|he|she)['’](?=s\s))(?:(?:now|only|just|still|usually|normally|always)\s+)*(?P<verb>[a-z]+)(?:\s+(?:us|me|them|him|her|up|for|only|just|about|around|roughly|nearly|under|over|less than|more than|at most|at least|the \w+))*\s+$", re.I)


def told_twice(text: str, before: Quantity, after: Quantity) -> bool:
    """"Heating the oven needed 40 minutes. Since I cleaned it, it needs 25.": the same verb, first in the past and then in the present about "it".

    A word such as "since" or "with" has to say that something changed, or the train that took 40 minutes and the walk from the station would be one thing.
    """
    begin = max(text.rfind(mark, 0, after.start) for mark in ".!?;") + 1
    now = IT_NOW.search(text[begin:after.start])
    if before.end > begin or not now or not SINCE_THEN.search(text[begin:after.start]):
        return False
    verb = "is" if now["verb"].lower() == "s" else now["verb"].lower()
    plain = {"is": "be", "are": "be", "has": "have", "goes": "go"}.get(verb) or re.sub(r"s$", "", verb)
    past = PAST_OF.get(verb) or PAST_OF.get(plain) or f"{re.sub('y$', 'i', plain.removesuffix('e'))}[a-z]?ed"
    clause = text[max(text.rfind(mark, 0, before.start) for mark in ".!?;") + 1:before.start]
    return bool(re.search(rf"\b(?:{past}|used to {plain})\b", clause, re.I))


def _same_unit(found: list[Quantity], text: str) -> list[Quantity]:
    """In "It needed 40 minutes. Since I cleaned it, it needs 25." the 25 are minutes too."""
    for i, a in enumerate(found[:-1]):
        b = found[i + 1]
        if a.dimension not in ("count", "times", "rank", "points", "percent") and b.dimension == "count" and not b.noun and a.amount and a.unit and re.match(r"\s*(?:[.;,!?)]|$|now\b|instead\b|today\b|and\b)", text[b.end:]) and told_twice(text, a, b):
            shared = a.value / a.amount
            found[i + 1] = replace(b, dimension=a.dimension, value=b.value * shared, step=b.step * shared, unit=a.unit, rate=b.rate or a.rate, text=f"{a.unit}{b.text}" if a.unit in CURRENCY else f"{b.text} {a.unit}")
    return found


def _compound(found: list[Quantity], text: str) -> list[Quantity]:
    """"5 feet 10 inches" and "2 years and 3 months" are one amount each."""
    out: list[Quantity] = []
    for q in found:
        last = out[-1] if out else None
        joined = last and re.fullmatch(r"\s+(?:and\s+(?P<vague>(?:just |a little )?(?:over|under|about|around|almost|nearly|roughly|more than|less than)\s+)?)?", text[last.end:q.start])
        if joined and last.amount and last.amount == round(last.amount) and last.dimension in ("time", "calendar", "length", "mass") and last.bound != "~" \
                and not re.search(r"\b(?:between|from)\s*$", text[max(0, last.start - LOOK_BACK):last.start], re.I):
            size, part = last.value / last.amount, q.value / 86_400 / 30.44 if (last.dimension, q.dimension) == ("calendar", "time") else q.value if q.dimension == last.dimension else 0
            if 0 < part < size and q.amount == round(q.amount):
                whole = last.value + part
                out[-1] = replace(last, value=whole, amount=whole / size, end=q.end, text=text[last.start:q.end], step=q.step if q.dimension == last.dimension else 1.0, rate=q.rate, nouns=q.nouns,
                                  loose=last.loose or bool(joined["vague"]))      # "4 years and over 280 days"
                continue
        out.append(q)
    return out


OF_THEM = re.compile(r"\s+of\s+(?:them|these|those|which|whom)\b", re.I)
PLACE_OF = re.compile(rf"\b{_RANK}\s+(?:place\s+)?(?:out\s+)?of\s+(?:the\s+)?$", re.I)       # "fourth of ten": ten of whatever took part


def _named(found: list[Quantity], text: str) -> list[Quantity]:
    """"30 bugs, 12 of them in the parser": the 12 are bugs too. So are the 60 in "Fixed 45 bugs. There were 60 in total", when nothing else is counted."""
    counts = [q for q in found if q.dimension == "count" and q.noun]
    only = counts[0] if len({concept(q.noun) for q in counts}) == 1 else None
    last: Quantity | None = None
    for i, q in enumerate(found):
        if q.dimension != "count":
            continue
        if not q.noun and not re.match(r"\s+(?:each|apiece)\b", text[q.end:], re.I):   # "eight volunteers packed 60 each": 60 of what?
            whole = last if last and OF_THEM.match(text, q.end) else None if PLACE_OF.search(text[:q.start]) or re.match(r"\s+(?:out\s+)?of\b(?!\s+(?:them|these|those|which|whom)\b)", text[q.end:]) else only
            if whole:
                found[i] = q = replace(q, noun=whole.noun, nouns=whole.nouns, guessed=whole is not last or not OF_THEM.match(text, q.end))
        if q.noun:
            last = q
    return found


TAKES = r"\b(?:takes?|took|taken|taking|needs?|needed|lasts?|lasted|sav(?:e|es|ed|ing)|by|than|under|within|in|to|from)\s+(?:about |around |almost |nearly |only |just |up to )?"
AN_HOUR = rf"{TAKES}(?P<an>an? (?P<hour>hour|minute))\b(?!\s+(?:and a|of|ago|away|before|after))|\b(?P<less>an? (?P<hour2>hour|minute))\b(?=\s+(?:faster|quicker|slower|shorter|longer|less|more|earlier|later)\b)"
CHANGED = re.compile(r"\b(?:reduc|cut|lower|decreas|drop|fell|fall|shr[aiu]nk|sav|declin|trim|slash|shorten|slim|increas|rais|rose|ris|grew|grow|gain|boost|improv|went|gone|mov|brought|took|taken|climb|jump|slid|expand|scal|sped|speed|chang|doubl|tripl|halv)\w*", re.I)


ARROW = r"(?:-{1,2}>|=>|→)"


def _pairs(found: list[Quantity], text: str) -> list[Quantity]:
    """"40 to 10 minutes" shares one unit, and "between 60% and 85%" is a range rather than two facts."""
    listed = False
    for i in reversed(range(len(found) - 1)):   # right to left, so "401, 398 and 405 degC" passes its unit along
        a, b = found[i], found[i + 1]
        joint = re.fullmatch(rf"\s*(?P<word>to|and|or|-|–|{ARROW}|,(?:\s*(?:and|or))?)\s*", text[a.end:b.start])
        if not joint:
            listed = False
            continue
        # A bare comma only carries a unit inside a list: "groups of 4, 90 minutes each" holds two unrelated numbers.
        comma, listed = joint["word"] == ",", listed or joint["word"] != "," or (i > 0 and bool(re.fullmatch(r"\s*,\s*", text[found[i - 1].end:a.start])))
        if comma and not listed:
            continue
        lead = text[max(0, a.start - LOOK_BACK):a.start]
        if a.dimension in MONEY and b.dimension == "count" and not b.noun and (joint["word"] in ("-", "–", "to") or joint["word"] == "and" and re.search(r"\bbetween\s*$", lead, re.I)):
            found[i + 1] = b = replace(b, dimension=a.dimension, unit=a.unit)     # "$15–25 million"
        if a.dimension == "count" and not a.noun and b.amount and b.dimension not in ("count", "times", "rank"):
            shared = b.value / b.amount
            if b.dimension in MONEY:
                continue
            found[i] = a = replace(a, dimension=b.dimension, value=a.value * shared, step=a.step * shared, unit=b.unit)
        # "from $2 to $3 million", "from 2 to 3 million users"
        if joint["word"] in ("to", "-", "–", "and") and a.dimension == b.dimension and a.value < 1000 <= b.value and a.step <= 1 and (scale := _scale_word(b.text)):
            found[i] = a = replace(a, value=a.value * scale, amount=a.amount * scale, step=a.step * scale, noun=a.noun or b.noun, text=a.text + _scale_text(b.text))
        collected = a.dimension in MONEY and re.search(r"\brais(?:ed|es?|ing)\s+$", lead, re.I)       # "raised £20 to £40": nobody raised it from the one to the other
        plain = joint["word"] == "to" and a.value < b.value and not re.search(r"\bfrom\s+(?:[\w ]{0,20})?$", lead, re.I) and (collected or not CHANGED.search(lead[-24:]))
        between = joint["word"] in ("-", "–") or plain or re.search(r"\bbetween\s*$", lead, re.I) or re.search(
            r"\b(?:rang\w+|var(?:y|ied|ies|ying)|aged?|ages|anywhere|anything|run(?:s|ning)?|prices?|priced|costs?|costing|scores?)\b[\w ]{0,14}\bfrom\s*$", lead, re.I)
        if a.dimension == b.dimension and between:
            low, high = sorted((a.value, b.value))
            found[i], found[i + 1] = replace(a, low=low, high=high, noun=a.noun or b.noun, nouns=a.nouns or b.nouns), replace(b, low=low, high=high)
    for i, a in enumerate(found[:-1]):   # "went from 5 minutes to 3" passes the unit forward
        b = found[i + 1]
        if a.dimension not in ("count", "times", "rank", "points", *MONEY) and b.dimension == "count" and not b.noun and a.amount and (re.fullmatch(rf"\s*{ARROW}\s*", text[a.end:b.start])
                or re.fullmatch(r"\s*to\s*", text[a.end:b.start]) and re.search(r"\bfrom\s+(?:an? (?:average|median|mean|peak|high|low) of\s+)?(?:about |around |nearly |over )?$", text[max(0, a.start - LOOK_BACK):a.start], re.I)):
            shared = a.value / a.amount
            found[i + 1] = replace(b, dimension=a.dimension, value=b.value * shared, step=b.step * shared, unit=a.unit, text=f"{b.text}{a.unit}" if a.unit == "%" else f"{b.text} {a.unit}")
    return found


SCALED = re.compile(r"(?<=[\d ])(k|K|M|bn|mn|m|(?i:thousand|lakh|million|crore|billion))s?$")


def _scale_text(written: str) -> str:
    m = SCALED.search(re.sub(rf"\s+(?:{UNIT_PATTERN})$", "", written, flags=re.I))
    return "" if not m else f" {m[1]}" if len(m[1]) > 2 else m[1]


def _scale_word(written: str) -> float:
    m = SCALED.search(re.sub(rf"\s+(?:{UNIT_PATTERN})$", "", written, flags=re.I))
    return 0.0 if not m else 1e6 if m[1] == "m" else SUFFIX.get(m[1], SCALE.get(m[1].lower(), 0.0))


@dataclass(frozen=True)
class Change:
    """A measured move from one value to another."""
    before: Quantity
    after: Quantity
    source: str
    start: int
    end: int
    about: str = ""   # the words around it: what changed

    @property
    def relative(self) -> float:
        return (self.after.value - self.before.value) / abs(self.before.value) * 100 if self.before.value else float("inf")

    @property
    def points(self) -> float:
        return self.after.value - self.before.value


EARLIER = re.compile(r"\b(?:used to|previously|before|originally|initially|formerly|at first|at the (?:start|beginning)|to (?:begin|start) with|when I (?:started|joined|arrived|began|took over)|"
                     r"started (?:with|at|out at|on)|had been|instead of|rather than|down from|up from|compared (?:to|with)|(?<!her )(?<!his )(?<!my )(?<!our )(?<!their )last year)\b", re.I)
LATER = re.compile(r"\b(?:now|today|currently|after(?:wards)?|since|by the end|at the end|ended (?:with|at|up)|when I left|these days|finally|nowadays|became|later|by the time)\b", re.I)
A_PLACE = re.compile(rf"\b{_RANK}\b(?!-|\s+(?:years?|half|phase|stage|draft|course|part|term|semester|time|round|aid|floor|class|person|grade|day|week|month)\b)", re.I)
PLACING = re.compile(r"\b(?:came|ranked|placed|finished|finishing|rose|climbed|moved|went|jumped|dropped|fell|slipped|improved)\b", re.I)
THE_ONE_BEFORE = re.compile(r"\bthe\s+(?:(?:year|season|month|week|term|day|time|round)\s+before|previous\s+(?:year|season|month|week|term|day|time|round))\b|\b(?:a|one)\s+(?:year|season|month|week)\s+(?:before|earlier)\b", re.I)
IT_WAS = re.compile(r"\b(?:it|that|there|they|we|I)\s+(?:was|were|had|used to)\b", re.I)
OLD, NEW = re.compile(r"\bold(?:er)?\b", re.I), re.compile(r"\bnew(?:er)?\b", re.I)   # only as a pair: "3 new laptops" is not a later number of laptops
DATED = re.compile(rf"\b(?P<month>{MONTH})\b\.?(?:\s+(?P<year>\d{{4}}))?|\b(?P<alone>(?:19|20)\d\d)\b", re.I)
WAS, IS = re.compile(r"\b(?:was|were|took|had|got|stood at)\b", re.I), re.compile(r"\b(?:is|are|takes?|has|have|gets?|stands at|it's)\b", re.I)
STATISTIC = re.compile(r"\b(?:median|average|mean|typical|longest|shortest|highest|lowest|maximum|minimum|max|min|peak|fastest|slowest|worst|best|usual|p\d\d|\d\dth percentile)\b", re.I)
RANGED = re.compile(r"\b(?:rang\w+|var(?:y|ied|ies|ying)|aged?|ages|anywhere|anything|staffed|open|run(?:s|ning)?|prices?|priced|costs?|costing|scores?|between)\b[\w ]{0,14}\bfrom\s*$", re.I)
CUES = re.compile(f"{EARLIER.pattern}|{LATER.pattern}|{WAS.pattern}|{IS.pattern}", re.I)


def part(text: str, q: Quantity) -> str:
    """The stretch of the sentence a value sits in."""
    return _stretch(text, q.start, q.end)


def _stretch(text: str, start: int, end: int) -> str:
    begin = max(0, start - 4 * LOOK_BACK)
    left = begin + max((m.end() for m in re.finditer(r"[.;:!?]\s|,\s|\s(?:and|but|while|whereas)\s", text[begin:start])), default=0)
    right = re.search(r"[.;:!?](?:\s|$)|,\s|\s(?:and|but|while|whereas)\s", text[end:])
    return text[left:end + right.start()] if right else text[left:]


def _moment(part: str) -> tuple[str, bool]:
    """"before", "after" or "" when the wording does not say, and whether it says so outright or only by its tense."""
    early, late = bool(EARLIER.search(part)), bool(LATER.search(part))
    if early != late:
        return "before" if early else "after", True
    if early and late:   # "is now 4 minutes, down from 20" keeps its halves apart, so both in one stretch cannot be told
        return "", False
    was, now = bool(WAS.search(part)), bool(IS.search(part))
    return "" if was == now else "before" if was else "after", False


def _by_date(parts: list[str]) -> list[str]:
    """"In January 12% were late, by April it was 8%": the calendar gives the order."""
    dates = []
    for part in parts:
        found = [m for m in DATED.finditer(part) if m["month"] != "may"]   # "may" is mostly a verb
        if len(found) != 1:
            return ["", ""]
        dates.append((int(found[0]["year"] or found[0]["alone"] or 0), MONTHS[found[0]["month"].lower()] if found[0]["month"] else 0))
    (y1, m1), (y2, m2) = dates
    if bool(y1) != bool(y2) and (m1 == 0 or m2 == 0) or dates[0] == dates[1]:
        return ["", ""]
    first = (m1, m2) if not (y1 and y2) else (dates[0], dates[1])
    return ["before", "after"] if first[0] < first[1] else ["after", "before"]


def _topic(part: str) -> set[str]:
    return {concept(t.text) for t in tokens(CUES.sub(" ", part)) if t.low not in STOP and t.low not in ("old", "new", "older", "newer", "first", "last", "final", "next", *MONTHS) and not t.text[0].isdigit() and t.low not in UNITS and t.low not in SMALL and t.low not in TENS}


def changes(text: str, source: str = "") -> list[Change]:
    """Pairs of values where one replaced the other. Without words that say which came first, there is no change to report."""
    found, quantities, spans = [], [q for q in extract(text, source) if q.dimension not in ("rank", "times", "points")], sentences(text)
    for before, after in zip(quantities, quantities[1:], strict=False):
        lead, gap = text[max(0, before.start - LOOK_BACK):before.start], text[before.end:after.start]
        explicit = re.search(rf"\bfrom\s*(?:{LOOSELY})?$", lead, re.I) and re.fullmatch(rf"[\w '’-]{{0,40}}\bto\s*(?:{LOOSELY})?", gap, re.I) and not RANGED.search(re.sub(rf"\s*(?:{LOOSELY})$", " ", lead, flags=re.I))
        dated = re.fullmatch(r"[\w ]{0,14}\bin \w+ and\s*", gap)
        # "Rewrote the query, 9 s to 0.8 s" and "9 s -> 0.8 s": nobody writes a range from the top down.
        noted = re.fullmatch(rf"\s*{ARROW}\s*(?:{LOOSELY})?", gap) or before.dimension in ("percent", *MEASURED) and before.value > after.value and re.fullmatch(rf"\s+to\s+(?:{LOOSELY})?", gap, re.I)
        nouns = before.dimension != "count" or not before.noun or not after.noun or same_noun(before, after)
        if before.dimension == after.dimension and before.low is None and nouns and (explicit or dated or noted):
            about = text[slice(*sentence_at(spans, before.start) or (0, len(text)))]
            found.append(Change(before, after, source, before.start, after.end, about))
    if found:
        return found
    # No "from X to Y", but exactly two values of one kind, and the wording around them says which is the old one.
    kinds: dict[tuple[str, str], list[Quantity]] = {}
    for q in quantities:
        kinds.setdefault((q.dimension, concept(q.noun) if q.dimension == "count" and q.noun else ""), []).append(q)
    if ("count", "") in kinds:   # "18 before and 30 after" leaves out the noun the second time
        named = [k for k in kinds if k[0] == "count" and k[1]]
        if len(named) == 1:
            kinds[named[0]] = sorted(kinds[named[0]] + kinds.pop(("count", "")), key=lambda q: q.start)
    for (dimension, _), pair in kinds.items():
        if len(pair) != 2 or dimension == "calendar" or pair[0].value == pair[1].value or pair[0].low is not None or any(OF_THEM.match(text, q.end) for q in pair):
            continue
        parts = [part(text, q) for q in pair]
        (one, plain_one), (two, plain_two) = [_moment(p) for p in parts]
        when, topics = [one, two], [_topic(p) - {concept(n) for q in pair for n in q.nouns} for p in parts]
        named = [set(m.lower() for m in STATISTIC.findall(p)) for p in parts]
        between, twice = text[pair[0].end:pair[1].start], False
        if re.search(r"\b(?:instead of|down from|up from|rather than|compared (?:to|with))\b", between, re.I):
            when = ["after", "before"]
        elif OLD.search(parts[0]) and NEW.search(parts[1]) or NEW.search(parts[0]) and OLD.search(parts[1]):
            when = ["before", "after"] if OLD.search(parts[0]) and not NEW.search(parts[0]) else ["after", "before"]
        elif any(dated := _by_date(parts)):
            when = dated
        elif (twice := told_twice(text, *pair)) or when == ["", "after"] and plain_two or when == ["before", ""] and plain_one:   # tense alone is no evidence of a change: "had 12, bought 3"
            when = ["before", "after"]
        elif _told_backwards(when, plain_two, parts[1]):
            when = ["after", "before"]
        apart = named[0] != named[1] and all(named) or (not twice and topics[0] and topics[1] and not topics[0] & topics[1]
                                                        and not re.search(r"\b(?:it|they|this|that|we|these|ones?)\b", parts[1], re.I))
        if set(when) != {"before", "after"} or apart:
            continue
        early, late = (pair[0], pair[1]) if when[0] == "before" else (pair[1], pair[0])
        found.append(Change(early, late, source, pair[0].start, pair[1].end, text[max(0, text.rfind(".", 0, pair[0].start) + 1):pair[1].end]))
    return found


def _told_backwards(when: list[str], plain: bool, second: str) -> bool:
    """"320 subscribers, it was 180 when I took over" and "fourth this season, seventh the year before" name the old value last."""
    return when == ["", "before"] and bool(THE_ONE_BEFORE.search(second) or plain and IT_WAS.search(second))


def _place(said: str) -> int:
    return int(RANKS.get(said.lower()) or re.match(r"\d+", said)[0])


def ranks(text: str) -> list[tuple[re.Match[str], re.Match[str], int]]:
    """"We finished fourth of ten last season, and seventh the year before": the earlier place, the later one, and how many places up that is.

    A rank has no percentages, so these stay out of `changes`.
    """
    found = []
    for a, b in sentences(text):
        pair = [m for m in A_PLACE.finditer(text, a, b)]
        if len(pair) != 2 or not PLACING.search(text, a, b) or any(re.match(r"\s+(?!place|position|out|of|in|on|at|and|but|by|within|over|after|the|this|last|a)[a-z]", text[m.end():b]) for m in pair if m is not pair[0] or not text[m.end():].startswith(" to ")):
            continue
        parts = [_stretch(text, m.start(), m.end()) for m in pair]
        (one, _), (two, plain_two) = [_moment(p) for p in parts]
        order = [one, two] if {one, two} == {"before", "after"} else _by_date(parts)
        moved = re.search(r"\bfrom\s*$", text[a:pair[0].start()], re.I) and re.fullmatch(r"\s*(?:place\s+)?to\s*", text[pair[0].end():pair[1].start()], re.I)
        backwards = order == ["after", "before"] or _told_backwards([one, two], plain_two, parts[1])
        if up := _place(pair[0].group()) - _place(pair[1].group()) if moved or backwards or order == ["before", "after"] else 0:
            found.append((pair[1], pair[0], -up) if backwards else (pair[0], pair[1], up))
    return found


LOOSELY = r"(?:up to|close to|as much as|as little as|no more than|about|around|roughly|nearly|almost|just|only|under|over|below|above|less than|more than|just under|just over|at most|at least) "
A_HEAD = re.compile(r"\s*(?:a|per)\s+(?:head|person|pupil|child|student|guest|customer|member|team|player|visitor|unit|item|copy|piece|seat|room|table|ticket)\b", re.I)
EACH = re.compile(r"\b(?:for |in |on |with |of |to )?(?:each|every)\b(?!\s+other\b)(?:\s+(?:one|of\s+(?:the|them|these|those|our|my)))?|\bapiece\b", re.I)
PERIODS = {"second", "minute", "hour", "day", "week", "month", "year", "time", "night", "morning", "evening", "shift"}
MEASURED = {"time", "bytes", "length", "mass", "volume", *MONEY}


def _product(factors: list[Quantity], text: str, source: str) -> Quantity | None:
    measured = [q for q in factors if q.dimension in MEASURED]
    if factors and factors[0].dimension == "count" and not factors[0].noun:   # "groups of 4, 90 minutes each" does not say how many groups
        return None
    if not 2 <= len(factors) <= 4 or len(measured) > 1 or not all(q.is_point and not q.loose and q.low is None and not q.rate for q in factors):
        return None
    value = 1.0
    for q in factors:
        value *= q.value
    kind = measured[0] if measured else None
    return Quantity(value, kind.dimension if kind else "count", unit=kind.unit if kind else "", noun="*", source=source, sentence=text, start=factors[0].start, end=max(q.end for q in factors),
                    amount=value / (kind.value / kind.amount) if kind and kind.amount else value, text="", derivation=" x ".join(re.sub(r"\s+times$", "", q.shown) for q in factors))


LANGUAGE = re.compile(r"\b(?:Arabic|Bengali|Cantonese|Catalan|Croatian|Czech|Danish|Dutch|English|Estonian|Farsi|Finnish|French|German|Greek|Gujarati|Hebrew|Hindi|Hungarian|Icelandic|Indonesian|Irish|Italian|Japanese|"
                      r"Korean|Latin|Latvian|Lithuanian|Malay|Mandarin|Marathi|Norwegian|Persian|Polish|Portuguese|Punjabi|Romanian|Russian|Serbian|Slovak|Slovene|Somali|Spanish|Swahili|Swedish|Tagalog|Tamil|Telugu|"
                      r"Thai|Turkish|Ukrainian|Urdu|Vietnamese|Welsh|sign language)\b")


def languages(text: str, source: str = "") -> Quantity | None:
    """"English and Spanish calls" were taken in two languages, though nobody wrote a two."""
    named = {m.group(): m for m in reversed(list(LANGUAGE.finditer(text)))}
    if len(named) < 2:
        return None
    first, last = min(m.start() for m in named.values()), max(m.end() for m in named.values())
    told = sorted(named, key=lambda name: named[name].start())
    return Quantity(len(named), "count", noun="language", nouns=("language",), start=first, end=last, sentence=text, source=source, amount=len(named), derivation=f"{', '.join(told[:-1])} and {told[-1]}")


def derived(quantities: list[Quantity], text: str, source: str = "") -> list[Quantity]:
    """Facts that follow by arithmetic: repeated designs, annualised rates and shares.

    A product needs a word that hands one number out to another: "each was repeated three times", "4 workshops with 12 people in each".
    """
    out: list[Quantity] = []
    spans = sentences(text)
    within: dict[tuple[int, int] | None, list[Quantity]] = {}
    for q in quantities:
        if q.dimension in ("count", "times", *MEASURED):
            within.setdefault(sentence_at(spans, q.start), []).append(q)
    for i, (a, b) in enumerate(spans):
        here = within.get((a, b), [])
        for m in EACH.finditer(text[a:b]):
            named = noun_phrase(text, a + m.end(), b)
            if named and stem(named[0]) in PERIODS:   # "each week" makes a rate, not a repetition
                break
            earlier = [q for q in within.get(spans[i - 1], []) if q.dimension == "count" and q.noun] if i else []
            handed = stem(named[-1]) if named else ""
            owner = [q for q in earlier if handed and concept(handed) == concept(q.noun)] or (earlier[-1:] if re.match(r"\s*(?:each|every one)\b", text[a:b], re.I) and _bare(text[a + m.end():b]) else [])
            if handed and not owner and not any(concept(handed) == concept(q.noun) for q in here if q.noun):
                break   # "Each patient fills in 3 forms" says nothing about the 12 rooms before it
            product = _product([*owner, *[q for q in here if q not in owner]], text[spans[i - 1][0] if owner else a:b], source)
            if product:
                out.append(product)
            break   # one design per sentence: a partial product is a number nobody ran
        for price in here:
            if A_HEAD.match(text, price.end) and price.dimension in MEASURED and len(heads := [q for q in here if q.dimension == "count" and q.noun]) == 1 and (product := _product([heads[0], price], text[a:b], source)):
                out.append(replace(product, start=min(heads[0].start, price.start)))
        for x, y in zip(here, here[1:], strict=False):   # "two teams of five players"
            if x.dimension == "count" and x.noun and x.value > 1 and re.fullmatch(r"(?:\s+[\w'’-]+){1,3}\s+of\s+", text[x.end:y.start]) and not re.search(r"\bout of\s+$", text[x.end:y.start]) \
                    and not EACH.search(text[a:b]) and y.dimension in ("count", "time") and (product := _product([x, y], text[a:b], source)):
                out.append(replace(product, noun=y.noun if y.dimension == "count" else "*"))
    for i, q in enumerate(quantities):
        if q.rate == "month" and q.dimension in MONEY and q.is_point:
            out.append(replace(q, value=q.value * 12, amount=q.amount * 12, rate="year", derivation=f"{q.shown} x 12 months"))
        for span in quantities[i + 1:i + 2]:   # "30 orders a day, five days a week" is 150 a week, and "4 hours a week for 10 weeks" is 40 hours
            if q.rate and span.start > q.end and span.dimension in ("time", "calendar") and q.is_point and span.is_point and re.search(rf"\b{q.rate}s?\b", span.text, re.I) \
                    and re.fullmatch(r"(?:\s+[\w-]+)?\s+(?:per|an?|each|every)\s+\w+(?:\s*,|\s+(?:for|over|across|during))\s+(?:the\s+)?(?:last\s+)?", text[q.end:span.start], re.I):
                out.append(replace(q, value=q.value * span.amount, amount=q.amount * span.amount, rate=span.rate, end=max(q.end, span.end), derivation=f"{q.shown} a {q.rate} x {span.shown}"))
    for m in OTHERS.finditer(text):
        others = float(m["n"]) if m["n"].isdigit() else number_from_words(m["n"])
        if others:
            out.append(Quantity(others + 1, "count", noun="team-size", start=m.start("n"), end=m.end(), sentence=text, source=source, amount=others + 1,
                                derivation=f"{m.group()[5:]} and the applicant"))
    for x in quantities:
        if x.dimension == "count" and x.value > 1 and x.is_point and not x.loose and re.match(r"\s+of\s+us\b", text[x.end:], re.I):
            out.append(replace(x, noun="team-size", derivation=f"{x.shown} of us"))
            out.append(replace(x, noun="person", value=x.value - 1, amount=x.amount - 1, derivation=f"{x.shown} of us, less the applicant"))
    out += [found] if (found := languages(text, source)) else []
    whole = None
    for x, earlier in zip(quantities, [None, *quantities], strict=False):
        whole = earlier if earlier and earlier.dimension == "count" else whole
        if whole and x.dimension == "count" and OF_THEM.match(text, x.end) and 0 < x.value <= whole.value and x.is_point and whole.is_point and not (x.loose or whole.loose):
            out.append(Quantity(x.value / whole.value * 100, "percent", unit="%", nouns=whole.nouns, start=whole.start, end=x.end, sentence=x.sentence, source=source,
                                amount=x.value / whole.value * 100, derivation=f"{x.shown} of {whole.shown}", base=whole.value))
    for x, y in zip(quantities, quantities[1:], strict=False):
        gap = text[x.end:y.start]
        share = re.fullmatch(r"\s*(?:out\s+)?of\s+(?:the |our |my |all |those )?", gap) or re.fullmatch(r"(?:\s+[\w'’-]+){1,3}\s+out of\s+(?:the |our |my |all |those )?", gap)
        if x.dimension == y.dimension == "count" and 0 < x.value <= y.value and x.is_point and y.is_point and not (x.loose or y.loose) and share:
            out.append(Quantity(x.value / y.value * 100, "percent", unit="%", nouns=y.nouns, start=x.start, end=y.end, sentence=x.sentence, source=source,
                                amount=x.value / y.value * 100, derivation=f"{x.shown} of {y.shown}", base=y.value))
    return out


def _bare(after_each: str) -> bool:
    """"Each was repeated", "Each had": no noun of its own, so it points back at the sentence before."""
    return bool(re.match(r"\s+(?:was|were|is|had|has|got|took|ran|lasted|held|of (?:them|these|those)|one|with)\b", after_each, re.I))


NOT_ADDITIVE = re.compile(r"\b(?:of (?:them|those|these|which|whom)|including|in total|altogether|overall|out of|old|new|versus|vs|compared|replaced|amended|limits?|average|median|maximum|minimum|each|every|per|target|goal|by|than)\b", re.I)


def totals(quantities: list[Quantity]) -> list[Quantity]:
    """Figures for the same kind of thing, added up: 12 calls in the morning and 8 in the afternoon are 20 calls.

    Whether they overlap is not something arithmetic can know, so a total only ever stops a false objection. It proves nothing.
    """
    groups: dict[tuple[str, str, str], list[Quantity]] = {}
    named: dict[tuple[str, str], Quantity] = {}     # the last thing counted in each sentence
    for q in quantities:
        earlier = named.get((q.source, q.sentence))
        if q.dimension == "count" and q.noun:
            named[q.source, q.sentence] = q
        if not q.is_point or q.derivation or q.loose or q.low is not None or q.value <= 0 or q.dimension not in {"count", "calendar", "time", *MONEY}:
            continue
        noun = concept(q.noun) if q.noun else ""
        if q.dimension == "count" and not noun:   # "12 calls in the morning and 8 in the afternoon"
            if not earlier:
                continue
            noun = concept(earlier.noun)
        groups.setdefault((q.dimension, noun, q.rate), []).append(q)
    out = []
    for group in groups.values():
        texts = list(dict.fromkeys(q.sentence for q in group))
        whole = sum(q.value for q in group)
        if len({q.value for q in group}) == 1 and len(texts) > 1:   # more likely one fact told twice
            continue
        if not 2 <= len(group) <= 4 or any(NOT_ADDITIVE.search(t) for t in texts) or 2 * max(q.value for q in group) == whole and len(group) > 2:
            continue
        if any(changes(t) for t in texts) or (len(texts) > 1 and changes(" ".join(texts))):
            continue
        first, noun = group[0], next((q.noun for q in group if q.noun), "")
        out.append(replace(first, value=whole, amount=sum(q.amount for q in group), noun=noun, end=group[-1].end if group[-1].source == first.source else first.end,
                           sentence=" ".join(texts), text="", derivation=" + ".join(q.shown for q in group)))
    return out


def close(a: float, b: float, tolerance: float = 0.006) -> bool:
    return abs(a - b) <= max(abs(a), abs(b), 1e-9) * tolerance


def rounds_to(claimed: Quantity, actual: float) -> bool:
    """Is this the same number, allowing for how precisely it was written? 99.5% is not 99.9%, while 1,486,000 is 1.5 million."""
    gap, size = abs(actual - claimed.value), abs(claimed.value)
    if gap <= size * 1e-6:
        return True
    unit = claimed.value / claimed.amount if claimed.amount else 1.0
    fine = claimed.step < unit * 0.999                                      # written with decimals
    scaled = claimed.step > unit * 1.001                                    # "1.5 million", "5K"
    if fine or scaled:
        return gap <= min(claimed.step / 2, size * (0.05 if fine and not scaled else 0.034)) * 1.0001
    whole = claimed.value / unit
    if actual / unit != round(actual / unit):                               # an average or a conversion, told as a whole number
        return gap <= min(unit / 2, size * 0.05) * 1.0001
    return whole % 10 == 0 and gap <= size * 0.006                          # 1,000 for 1,004


def allowed(q: Quantity) -> bounds.Values:
    """Every value the wording leaves open. "At least 40" is [40, ∞), "more than 40" is (40, ∞), and "40 to 60" holds both its ends."""
    if q.low is not None and q.high is not None:
        return bounds.Values(_tidy(q.low), _tidy(q.high))
    if q.bound in ROUGHLY:      # the number itself belongs to all three: "nearly 40" is no lie about 40
        below, above = (_tidy(_reach(q) * side) for side in ROUGHLY[q.bound])
        return bounds.Values(_tidy(q.value - below), _tidy(q.value + above))
    return bounds.stated(q.bound, _tidy(q.value))


def _reach(q: Quantity) -> float:
    """How far "about" reaches is a convention: a tenth, so about 40 is 36 to 44. A number told to three digits or more says how exact it
    is. "About 6,172" is not 5,600, so there it is half a step of the last digit."""
    written = Decimal(f"{abs(q.amount or q.value):.12g}").normalize().as_tuple()
    tenth, size = abs(q.value) / 10, abs(q.value / q.amount) if q.amount else 1.0
    step = (5 if written.digits[-1] == 5 else 1) * 10.0 ** int(written.exponent)
    return min(tenth, step / 2 * size) if len(written.digits) >= 3 else tenth


def _tidy(value: float) -> float:
    """0.1 + 0.2 is 0.3. Without this, a sum or a change of units could move an end past the number it should meet."""
    return float(f"{value:.12g}")


def _comes_whole(q: Quantity) -> bool:
    """Forty people are forty, and more than forty are at least 41. A rate, an average or half a loaf is not counted in whole things."""
    return q.dimension == "count" and not q.rate and float(q.value).is_integer() and not re.search(r"\baverag\w*|\bmean\b|\bper\b", q.sentence, re.I)


def relation(claimed: Quantity, actual: Quantity | float) -> str:
    """What the record says about a claimed amount: supported, contradicted or insufficient.

    Both are sets of values, and `bounds.relation` compares them. One thing comes on top, for two plain numbers: a line may
    tell the recorded number with fewer digits, 1.5 million for 1,486,000. Told with more digits than the record has, it is
    neither right nor wrong. A limit is not rounded, and neither is a number that somebody calls exact.
    """
    if not isinstance(actual, Quantity):
        actual = Quantity(float(actual), claimed.dimension)
    source, claim = allowed(actual), allowed(claimed)
    if _comes_whole(claimed) and _comes_whole(actual):
        source, claim = source.whole(), claim.whole()
    found = bounds.relation(source, claim)
    if found == CONTRADICTED and claimed.bound == actual.bound == "=" and claimed.low is None and actual.low is None and not claimed.exact:
        return SUPPORTED if rounds_to(claimed, actual.value) else INSUFFICIENT if rounds_to(actual, claimed.value) else found
    return found


def satisfies(claimed: Quantity, actual: Quantity | float) -> bool:
    """Does the record bear the claimed amount out? To leave out an "about" is how people tell a number and no new claim, unless the line says "exactly"."""
    if relation(claimed, actual) == SUPPORTED:
        return True
    return isinstance(actual, Quantity) and actual.bound in ROUGHLY and claimed.bound == "=" and claimed.low is None and not claimed.exact and rounds_to(claimed, actual.value)


def completed(claimed: Quantity, months: float) -> bool:
    """"Three years" for 38 months: whole years are counted when they are full, as in an age. Months are exact, and so is "exactly three years"."""
    if claimed.dimension != "calendar" or claimed.bound != "=" or claimed.low is not None or claimed.exact or not re.search(r"years?\b", claimed.text, re.I):
        return False
    return 0 <= months - claimed.value < (12 if claimed.value % 12 == 0 else 6)


def rules_out(claimed: Quantity, actual: Quantity) -> bool:
    """Can the two not both be true? "Thousands of" is too vague to rule anything out."""
    return not claimed.loose and not actual.loose and relation(claimed, actual) == CONTRADICTED


def per_unit(q: Quantity, body: str) -> bool:
    """"One project to each" states a share. The total is a product, so the share cannot refute it."""
    begins_each = re.match(r"\s*(?:each|every)\b", q.sentence, re.I)
    each_with = re.search(r"\beach (?:with|of|had|has|having|holds|holding|contains|containing)\s+(?:\w+\s+)?$", body[max(0, q.start - 30):q.start], re.I)
    shared_out = re.match(r"[\w -]{0,30}?\b(?:each|per|every|apiece)\b\s*(?P<of>\w*)", body[q.end:q.end + 45], re.I)
    return bool(begins_each or each_with or shared_out and not (q.rate and shared_out["of"].lower() == q.rate))      # "45 loaves every day" is a rate, not a share


def same_noun(claimed: Quantity, actual: Quantity) -> bool:
    if not claimed.noun or not actual.noun:
        return False
    if {claimed.noun, actual.noun} == {"team-size", "person"}:
        return True
    return claimed.noun == actual.noun or concept(claimed.noun) == concept(actual.noun)
