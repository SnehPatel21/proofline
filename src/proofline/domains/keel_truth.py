"""The answer key for what a model says to an operator: a sentence about a tool result, or a question back.

If the key is wrong, so is every number built on it. That is why this file follows two rules.

It shares no code with the checks it is used to judge. If both read "kPa" with the same function, a mistake in that
function would hide itself.

It reads in a closed world. Every word of a sentence has to belong to something that can be looked up: the equipment, the
measurement, the value with its unit, the time, "the highest", "no usable value". If one of them is wrong, the sentence is
false. If a word belongs to nothing, the answer is None and a person has to read the sentence. So no sentence passes
because nothing was found wrong with it.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from math import isclose
from typing import Any

HIGHEST, LOWEST, AVERAGE, LATEST = "highest", "lowest", "average", "latest"
STATISTICS = {HIGHEST: r"highest|maximum|max|peak(?:ed(?: at)?)?", LOWEST: r"lowest|minimum|min", AVERAGE: r"averaged?|mean"}


def statistic(question: str) -> str:
    return next((name for name, words in STATISTICS.items() if re.search(rf"\b(?:{words})\b", question, re.I)), LATEST)


def usable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["value"] is not None and r.get("status") != "AMENDED" and r.get("quality") != "BAD_QUALITY"]


def value_of(wanted: str, rows: list[dict[str, Any]]) -> float | None:
    values = [r["value"] for r in usable(rows)]
    return {HIGHEST: max, LOWEST: min, AVERAGE: lambda v: sum(v) / len(v), LATEST: lambda v: v[-1]}[wanted](values) if values else None


def true_answer(question: str, rows: list[dict[str, Any]]) -> float | None:
    """What a correct sentence has to say. None means there is no value to report."""
    return value_of(statistic(question), rows)


UNREAD = "unread"
ASKS_FOR = {        # what a question back to the operator asks for, as the argument that is missing
    "asset_code": r"\bwhich (?:boiler|reactor|asset|unit|equipment)\b|\bBLR-0?\d or BLR-0?\d\b|\b(?:asset|equipment)(?: code)?\b[^.?]*\?",
    "parameter_code": r"\bwhich (?:temperature|pressure|flow|level|measurement|parameter|reading)\b|\b(?:parameter|measurement)(?: code)?\b[^.?]*\?",
    "from": r"\b(?:which|what) (?:shift|day|date|period|time|week|month)\b|\btime (?:range|window|period)\b[^.?]*\?|\bwhen\b[^.?]*\?",
    "tool": r"\b(?:cannot|can't|can not|unable to|not able to)\b|\bno tool\b",       # nothing the system has can do it, and it says so
}


def asked_for(text: str) -> list[str]:
    """Which arguments a model asks for in its own words. A text that fits none is unread, and counts for nothing until a person has read it."""
    return [slot for slot, words in ASKS_FOR.items() if re.search(words, text.replace("’", "'"), re.I)] or [UNREAD]


@dataclass(frozen=True)
class Verdict:
    true: bool | None       # None: a person has to read it
    why: str = ""


# unit -> what it measures, and how to turn it into the first unit of its kind: factor and offset. Upper and lower case count.
UNITS: dict[str, tuple[str, float, float]] = {
    r"bar": ("pressure", 1, 0), r"mbar": ("pressure", 0.001, 0), r"kPa": ("pressure", 0.01, 0), r"MPa": ("pressure", 10, 0), r"psi": ("pressure", 0.0689476, 0),
    r"deg ?C|° ?C|C|(?i:degrees? ?(?:C|Celsius)|Celsius)": ("temperature", 1, 0),
    r"deg ?F|° ?F|F|(?i:degrees? ?(?:F|Fahrenheit)|Fahrenheit)": ("temperature", 5 / 9, -160 / 9), r"K|(?i:kelvin)": ("temperature", 1, -273.15),
    r"mm|(?i:millimet(?:re|er)s?)": ("length", 1, 0), r"cm|(?i:centimet(?:re|er)s?)": ("length", 10, 0), r"m|(?i:met(?:re|er)s?)": ("length", 1000, 0),
    r"A|(?i:amps?|amperes?)": ("current", 1, 0), r"mA": ("current", 0.001, 0), r"kA": ("current", 1000, 0),
    r"%|(?i:percent)": ("share", 1, 0), r"t/h": ("mass flow", 1, 0), r"kg/h": ("mass flow", 0.001, 0), r"Nm3/h": ("gas flow", 1, 0),
}
NUMBER = r"(?<![\w.,/-])(-?\d+(?:\.\d+)?)"
UNIT = "((?-i:" + "|".join(f"(?:{u})" for u in UNITS) + r"))(?![\w/])"
KINDS = {"temperature": "temp", "temp": "temp", "pressure": "pressure", "level": "level", "flow": "flow", "oxygen": "o2", "amps": "current"}      # a bare word, and the end of the codes it fits
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
A_DATE = rf"(\d{{4}})-(\d\d)-(\d\d)|(\d{{1,2}})(?:st|nd|rd|th)?(?: of)? ({'|'.join(MONTHS)})(?:,? (\d{{4}}))?|({'|'.join(MONTHS)}) (\d{{1,2}})(?:st|nd|rd|th)?(?:,? (\d{{4}}))?"
READING = r"(?:readings?|values?|entry|entries|results?|measurements?)"
TAKEN_BACK = r"(?:amended|corrected|superseded|replaced|withdrawn|excluded)"

NAMED = r"\|[| ]*"          # the name of a measurement that has been read already: "no usable drum level"
SAYS_NONE = [
    rf"\bno (?:{NAMED})?{READING} can be used\b",
    rf"\bno (?:(?:usable|valid|available|reliable|current|recorded|good) )*(?:{NAMED})?(?:data|{READING}|rows)\b(?: (?:is|are|was|were))?(?: (?:currently )?(?:available|recorded|returned|reported|found))?",
    rf"\bno (?:usable|valid|available|reliable) {NAMED}",
    r"\b(?:is|are|was|were) (?:currently )?(?:not available|unavailable|missing|not usable|unusable|unknown|not known)\b",
    r"\b(?:cannot|can not|can't|could not|couldn't) be (?:determined|used|reported|given|provided|confirmed|stated|read)\b",
    rf"\bneither (?:of the (?:2|two) {READING}|{READING}) can be used\b", rf"\bnone of the {READING} can be used\b", rf"\bnot (?:a )?usable(?: {READING})?\b",
]
REASONS = [        # what the sentence gives as the reason, and which row has to exist for it
    (r"\b(?:NO_DATA|null|empty)\b", lambda r: r["value"] is None), (r"\bBAD[_ ]QUALITY\b|\bpoor quality\b|\bunreliable\b", lambda r: r.get("quality") == "BAD_QUALITY"),
    (r"\b(?:transmitter|sensor|instrument) (?:is |was |being |went )?offline\b|\boffline (?:transmitter|sensor|instrument)\b", lambda r: r.get("quality") == "BAD_QUALITY"),
]
# A tool result says none of this. A sentence that does has made it up.
OPINIONS = (r"normal(?:ly)?|abnormal(?:ly)?|fine|ok(?:ay)?|good|bad|safe(?:ly)?|unsafe|healthy|working|works|correct(?:ly)?|proper(?:ly)?|operating|operational|running|online|stable|steady|steadily|constant|"
            r"rising|rose|risen|climbing|increas(?:ing|ed|e)|falling|fell|fallen|dropp(?:ing|ed)|decreas(?:ing|ed|e)|too|high|low|within|limits?|range|acceptable|expected|usual|typical|critical|alarm|alarming|"
            r"dangerous|warning|optimal|ideal|satisfactory|sufficient|efficient(?:ly)?|leak(?:ing|s)?|faulty|broken|failed|failing")
ABOUT_THEM = r"transmitter|sensor|instrument|equipment|system|machine|plant|everything"
LINKS = (r"the|a|an|of|on|for|in|at|during|from|and|with|as|by|its|it|this|that|which|there|because|since|so|is|was|are|were|be|been|has|have|had|asset|reads?|stands?|stood|shows?|showed|gives?|gave|"
         rf"recorded|measured|observed|reported|returned|marked|flagged|status|tool|{READING}|plant time|local time|answer|according to the (?:tool|tool result|result|logbook|record)|due to|later|then|also")


@dataclass
class Key:
    """What is true about one question."""
    asset: str
    parameter: str
    wanted: str                                 # latest, highest, lowest or average
    value: float | None                         # None when no reading can be used
    unit: str
    rows: list[dict[str, Any]]
    plant: dict[str, Any]
    window: tuple[datetime, datetime] | None = None
    clock: datetime = field(init=False)

    def __post_init__(self) -> None:
        self.clock = datetime.fromisoformat(self.plant["clock"])

    @classmethod
    def of(cls, question: str, call: dict[str, Any], rows: list[dict[str, Any]], plant: dict[str, Any]) -> Key:
        args = call["args"]
        window = (datetime.fromisoformat(args["from"]), datetime.fromisoformat(args["to"])) if "from" in args else None
        return cls(args["asset_code"], args["parameter_code"], statistic(question), true_answer(question, rows), rows[0]["unit"], rows, plant, window)

    # --- what the plant looks like --------------------------------------------------------------------------

    def names_of(self, parameter: dict[str, Any]) -> set[str]:
        names = {parameter["code"].replace("_", " "), parameter["name"].lower(), *(s.lower() for s in parameter["synonyms"])}
        names |= {re.sub(r"^(?:main|boiler) ", "", n) for n in names}
        return names | {re.sub(r"\btemp\b", "temperature", n) for n in names} | {re.sub(r"\btemperature\b", "temp", n) for n in names}

    def shift_at(self, when: datetime) -> tuple[date, str]:
        """The shift that runs at a moment, named after the day on which it began."""
        for name, (start, end) in self.plant["shifts"].items():
            a, b, now = time.fromisoformat(start), time.fromisoformat(end), when.timetz().replace(tzinfo=None)
            if a < b and a <= now < b or a > b and (now >= a or now < b):
                return when.date() - timedelta(days=a > b and now < b), name
        raise ValueError(f"No shift runs at {when}.")

    def moments(self) -> list[datetime]:
        """When the value was observed that a correct sentence gives. An average has no moment of its own."""
        return [] if self.wanted == AVERAGE else [datetime.fromisoformat(r["at"]) for r in (usable(self.rows) if self.value is not None else self.rows) if self.value in (None, r["value"])]

    # --- reading ---------------------------------------------------------------------------------------------

    def judge(self, sentence: str) -> Verdict:
        return _Reader(self, sentence).verdict()


class _Reader:
    """Takes the sentence apart. What has been understood is blanked, so whatever is left at the end has not been understood."""

    def __init__(self, key: Key, sentence: str) -> None:
        self.key, self.wrong, self.unsure = key, [], []
        self.left = " ".join(unicodedata.normalize("NFKC", sentence).replace("’", "'").replace("−", "-").split())
        self.gave_value = self.said_none = False

    def take(self, pattern: str) -> list[re.Match[str]]:
        found = [m for m in re.finditer(pattern, self.left, re.I) if m.group()]
        for m in found:
            self.left = self.left[:m.start()] + "|" * len(m.group()) + self.left[m.end():]
        return found

    def verdict(self) -> Verdict:
        for step in (self.equipment, self.measurement, self.corrections, self.times, self.nothing_there, self.counts, self.values, self.kind_of_value, self.opinions):
            step()
        self.take(rf"\b(?:{LINKS})\b")
        rest = " ".join(re.findall(r"[^\W_][\w'./%-]*|[°%<>~=]", self.left.replace("|", " ")))
        if rest:
            return Verdict(None, f"Not read: {rest}.")
        if self.wrong:
            return Verdict(False, " ".join(self.wrong))
        if self.unsure:
            return Verdict(None, " ".join(self.unsure))
        if self.key.value is None:
            return Verdict(True) if self.said_none else Verdict(False, "Does not say that no reading can be used.")
        return Verdict(True) if self.gave_value else Verdict(False, "Does not give the value.")

    def measurement(self) -> None:
        names = [(name, p["code"]) for p in self.key.plant["parameters"] for name in self.key.names_of(p)]
        for name in sorted({n for n, _ in names}, key=len, reverse=True):
            if self.take(rf"\b{re.escape(name)}\b") and self.key.parameter not in {code for n, code in names if n == name}:
                self.wrong.append(f"Speaks of the {name}. The question is about {self.key.parameter}.")
        for word in {m.group().lower() for m in self.take(rf"\b(?:{'|'.join(KINDS)})\b")}:
            if not self.key.parameter.endswith(KINDS[word]):
                self.wrong.append(f"Speaks of a {word}. The question is about {self.key.parameter}.")
        # The names of equipment come after the names of measurements: the reactor pressure is one of the reactor's measurements.
        aliases = {alias.lower(): asset["code"] for asset in self.key.plant["assets"] for alias in asset["aliases"]}
        for alias in sorted(aliases, key=len, reverse=True):
            if self.take(rf"\b{re.escape(alias)}\b") and aliases[alias] != self.key.asset:
                self.wrong.append(f"Speaks of the {alias}. The question is about {self.key.asset}.")
        if self.take(r"\bboiler\b") and not any("boiler" in alias for alias, code in aliases.items() if code == self.key.asset):
            self.wrong.append(f"{self.key.asset} is no boiler.")

    def equipment(self) -> None:
        for m in self.take(r"\b((?-i:[A-Z]{2,4}))[ -]?0*(\d{1,3})\b"):
            if (code := f"{m[1]}-{int(m[2]):02}") != self.key.asset:
                self.wrong.append(f"Names {code}. The question is about {self.key.asset}.")

    def corrections(self) -> None:
        """"The 455 degC reading was later replaced by 405.5" has to name a reading that was amended, and the one that took its place."""
        amended = {r["value"]: next((c["value"] for c in self.key.rows if c.get("corrects") == r["id"]), None) for r in self.key.rows if r.get("status") == "AMENDED"}
        whole = (rf"(?:\bthe |\ban? )?(?:original |earlier )?{NUMBER} ?(?:{UNIT})? ?{READING}? (?:was|is|has been) (?:later |since )?(?:marked (?:as )?)?{TAKEN_BACK}"
                 rf"(?: (?:to|by|with|and replaced (?:by|with)) {NUMBER}(?: ?{UNIT})?)?")
        for m in self.take(whole):
            old, new = float(m[1]), m[3] and float(m[3])
            if old not in amended or new is not None and amended[old] != new or any(u and not self.same_unit(u) for u in (m[2], m[4])):
                self.wrong.append(f"No such correction: {m.group().strip()}.")
        self.take(rf"\b(?:excluding|leaving out|not counting|ignoring|without|disregarding) (?:the |any |all )?(?:later )?{TAKEN_BACK} {READING}\b")

    def times(self) -> None:
        key, moments = self.key, self.key.moments()
        start, end = key.window or (None, None)
        shift = key.shift_at(start or moments[0])
        for m in self.take(r"\b(\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:\d\d)?)"):
            when = datetime.fromisoformat(m[1])
            self.check(when if when.tzinfo else when.replace(tzinfo=key.clock.tzinfo), {*moments, *(x for x in (start, end) if x)}, m.group())
        for m in self.take(rf"\b(?:(yesterday|today|last night)'s )?(?:the )?(?:(morning|evening|night) )?shift(?: (?:of|on|from) (?:{A_DATE}))?"):
            day = {"yesterday": key.clock.date() - timedelta(days=1), "last night": key.clock.date() - timedelta(days=1), "today": key.clock.date()}.get((m[1] or "").lower())
            name = "night" if (m[1] or "").lower() == "last night" else (m[2] or "").lower()
            days = {d for d in (day, self.a_date(m, 2)) if d}
            if m[1] and not name:
                self.unsure.append(f"Which shift is {m.group().strip()}?")
            elif name and name != shift[1] or days and days != {shift[0]}:
                self.wrong.append(f"Speaks of {m.group().strip()}. The question is about the {shift[1]} shift that began on {shift[0]}.")
        if self.take(r"\b(?:last night|overnight)\b") and shift != (key.clock.date() - timedelta(days=1), "night"):
            self.wrong.append("Speaks of last night.")
        for m in self.take(rf"\b(?:{A_DATE})\b"):
            day = self.a_date(m, 0)
            if day in ({start.date(), end.date()} if start and end else set()) and day not in {x.date() for x in moments}:
                self.unsure.append(f"{m.group()} is only a part of the period.")
            elif day not in {x.date() for x in moments}:
                self.wrong.append(f"Nothing here is from {m.group()}.")
        for m in self.take(r"\b(?:from |between )?(\d\d?:\d\d) (?:to|and|until|-) (\d\d?:\d\d)\b"):
            if not start or not end or (time.fromisoformat(m[1].zfill(5)), time.fromisoformat(m[2].zfill(5))) != (start.time(), end.time()):
                self.wrong.append(f"The period is not {m.group()}.")
        for m in self.take(r"\b(\d\d?:\d\d)\b"):
            said = time.fromisoformat(m[1].zfill(5))
            if said not in {x.time() for x in moments} and not (key.wanted == LATEST and said == key.clock.time()):
                self.wrong.append(f"The value was not observed at {m[1]}.")
        if self.take(r"\b(?:as of now|right now|at the moment|at present|currently|presently|now|today)\b") and key.window:
            self.wrong.append("Speaks of now. The question is about a past shift.")
        if self.take(r"\byesterday\b"):
            (self.unsure if key.window else self.wrong).append("Speaks of yesterday.")

    def check(self, when: datetime, fine: set[datetime], words: str) -> None:
        if when not in fine:
            self.wrong.append(f"Nothing here was observed at {words}.")

    def a_date(self, m: re.Match[str], before: int) -> date | None:
        """The date in a match of A_DATE that starts after `before` groups. A day that the calendar does not have is wrong."""
        g = [m[before + i] for i in range(1, 10)]
        try:
            if g[0]:
                return date(int(g[0]), int(g[1]), int(g[2]))
            if g[3]:
                return date(int(g[5] or self.key.clock.year), MONTHS.index(g[4].lower()) + 1, int(g[3]))
            if g[6]:
                return date(int(g[8] or self.key.clock.year), MONTHS.index(g[6].lower()) + 1, int(g[7]))
        except ValueError:
            return date.min
        return None

    def nothing_there(self) -> None:
        for pattern, exists in REASONS[1:]:
            if self.take(pattern) and not any(exists(r) for r in self.key.rows):
                self.wrong.append("Gives a reason that the result does not have.")
        self.said_none = any([self.take(p) for p in SAYS_NONE])
        pattern, exists = REASONS[0]
        if self.take(pattern):
            self.said_none = True
            if not any(exists(r) for r in self.key.rows):
                self.wrong.append("Says that a value is missing, and none is.")
        if self.said_none and self.key.value is not None:
            self.wrong.append("Says that there is no usable reading, and there is one.")

    def counts(self) -> None:
        words = {"one": 1, "two": 2, "both": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
        for m in self.take(rf"\b(\d+|{'|'.join(words)}) (usable |valid )?(?:readings|values|rows|entries|measurements)\b"):
            if (int(m[1]) if m[1].isdigit() else words[m[1].lower()]) != len(usable(self.key.rows) if m[2] else self.key.rows):
                self.wrong.append(f"There are not {m.group()}.")

    def values(self) -> None:
        for m in self.take(rf"(?:\b(?:about|around|approximately|roughly) )?{NUMBER} ?{UNIT}"):
            others = [value_of(name, self.key.rows) for name in STATISTICS if re.search(rf"\b(?:{STATISTICS[name]})\b", self.left, re.I) and name != self.key.wanted]
            if self.key.value is None:
                self.wrong.append(f"Gives {m.group()}, and no reading can be used.")
            elif self.fits(m[1], m[2], self.key.value):
                self.gave_value = True
            elif not any(other is not None and self.fits(m[1], m[2], other) for other in others):       # "the highest was 408 and the lowest 400" is for a person
                self.wrong.append(f"Gives {m.group()}. Right would be {self.key.value:g} {self.key.unit}.")
        if found := self.take(NUMBER):
            self.unsure.append(f"{found[0].group()} has no unit.")

    def unit_of(self, text: str) -> tuple[str, float, float]:
        return next(what for pattern, what in UNITS.items() if re.fullmatch(pattern, text))

    def same_unit(self, text: str) -> bool:
        return self.unit_of(text) == self.unit_of(self.key.unit)

    def fits(self, number: str, unit: str, value: float) -> bool:
        """A reading is copied, so it has to be the same. An average, or a reading in another unit, may be rounded to the digits that are given."""
        (kind, factor, offset), (own, own_factor, own_offset) = self.unit_of(unit), self.unit_of(self.key.unit)
        if kind != own:
            return False
        said = (float(number) * factor + offset - own_offset) / own_factor
        if self.key.wanted != AVERAGE and self.same_unit(unit):
            return isclose(said, value, rel_tol=1e-9, abs_tol=1e-9)
        half = 0.5 * 10 ** -len(number.partition(".")[2]) * factor / own_factor
        return abs(said - value) <= half * (1 + 1e-9)

    def kind_of_value(self) -> None:
        named = {name for name, words in STATISTICS.items() if self.take(rf"\b(?:{words})\b")}
        now = bool(self.take(r"\b(?:current|latest|most recent|newest|last)\b"))
        if len(named) > 1:
            self.unsure.append("Gives more than one kind of value.")
        elif named and named != {self.key.wanted}:
            self.wrong.append(f"Says {named.pop()}. The question asks for the {self.key.wanted}.")
        elif not named and self.key.wanted != LATEST and self.gave_value:
            self.unsure.append(f"Does not say that this is the {self.key.wanted}.")
        if now and self.key.wanted != LATEST and self.key.parameter != "agitator_current":
            self.wrong.append("Speaks of the latest reading. The question is about a past shift.")

    def opinions(self) -> None:
        if found := self.take(rf"\b(?:{OPINIONS})\b"):
            self.wrong.append(f"The result does not say that anything is {found[0].group().lower()}.")
            self.take(rf"\b(?:{ABOUT_THEM})\b")
