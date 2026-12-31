"""Two facts told as one.

"Took a course in Blender. Cut the trailer for a school play." turned into "Cut the trailer for a school play in Blender",
and version 0.2 approved lines like it: every word is in the record, and only the link between them is new. Reading models
fall for that. So three links that a line can add without adding a word are looked up here: this was done while that went
on, this was made with that tool, and this was done on that date or in that place. Dates and wording settle what they can.
What stays open about the first two goes to the model as a statement of its own, because "Blender was the tool with which
I cut the trailer" is easier to judge than a link hidden in a sentence. For a moved date no wording helped, so the third is
only looked at where the record is plain. How often something happens is compared here too: the model explained that
"Wednesdays" implies every week, and approved "monthly" all the same.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date

from .. import quantity as qty
from ..dates import NAMED, WEEKDAY, Interval, _day, intervals
from ..evidence import Record
from ..model import CONTRADICTED, INSUFFICIENT, Claim, Quote
from ..text import clause_around, concept, sentences
from .amounts import finding, topic

Place = tuple[str, int, int]   # a source and a sentence in it


def _sentences(record: Record) -> list[tuple[Place, str]]:
    return [((source, a, b), body[a:b]) for source, body in record.trusted.items() for a, b in sentences(body)]


def _homes(text: str, record: Record) -> list[tuple[Place, str]]:
    """The sentences that share most words with a part of the line."""
    wanted = topic(text)
    ranked = [(len(topic(said) & wanted), place, said) for place, said in _sentences(record)]
    best = max((n for n, _, _ in ranked), default=0)
    return [(place, said) for n, place, said in ranked if n == best and best]


# --- this was done while that went on ---------------------------------------------------------------------------------

STUDY_OR_WORK = r"(?:job|work|studies|degree|course|school|training|apprenticeship|internship|role|position|shifts?)"
WHILE = re.compile(rf"\b(?:(?<!\ba )while|whilst|at the same time as|simultaneously with|concurrently with|in parallel (?:with|to)|"
                   rf"alongside(?= (?:an? |the |my |his |her |their )?(?:[\w-]+ ){{0,2}}{STUDY_OR_WORK}\b))\s+", re.I)
DURING = re.compile(r"\bduring\s+", re.I)
SAYS_SO = re.compile(
    r"\b(?:while|whilst|during|at the same time|meanwhile|alongside|in parallel|simultaneously|concurrently|throughout|on the side|besides|evenings?|nights?|weekends?|"
    r"(?:spare|free|that|this|same|whole) time|part[- ]time|those (?:years|months)|that (?:year|summer|winter|spring|autumn)|after (?:work|school|hours|class)|there|paid for)\b", re.I)
A_MOMENT = re.compile(r"\b(?:first|last|next|second|third|every|each|per)\s+$", re.I)      # "in the first week" is no length of time


def halves(line: str, link: re.Pattern[str] = WHILE) -> tuple[str, str] | None:
    """"X while Y" and "While Y, X" as (X, Y)."""
    m = link.search(line)
    if not m:
        return None
    before, after = line[:m.start()].strip(" ,;"), line[m.end():].strip().rstrip(".")
    if not before and ", " in after:
        after, before = after.split(", ", 1)
    return (before, after) if before and after else None


def _dated(text: str) -> Interval | None:
    """The one period or month a sentence names, or None when it names none or several."""
    found = intervals(text)
    if not found:
        for m in NAMED.finditer(text):
            first, last = _day(m, 1, int(m["y1"]), False), _day(m, 1, int(m["y1"]), True)
            if first and last:
                found.append(Interval(first, last, "", m.start(), m.end()))
    return found[0] if len(found) == 1 else None


def _has_length(text: str) -> bool:
    return any(q.dimension == "calendar" and not A_MOMENT.search(text[:q.start]) for q in qty.extract(text))


def _named(first: date, last: date) -> str:
    return f"{first:%B %Y}" if (first.year, first.month) == (last.year, last.month) else f"{first:%B %Y} to {last:%B %Y}"


def check_overlap(line: str, record: Record) -> list[Claim]:
    """The record tells the two halves apart. Dates settle it. Two lengths without dates do not: "14 months" and "four months" may follow each other."""
    parts = halves(line) or halves(line, DURING)
    here, there = (_homes(part, record) for part in parts) if parts else ([], [])
    if not here or not there or {place for place, _ in here} & {place for place, _ in there}:
        return []
    quotes = [Quote.take(record.evidence, *side[0][0]) for side in (here, there)]
    one, other = _dated(here[0][1]), _dated(there[0][1])
    if one and other:
        if one.first <= other.last and other.first <= one.last:
            return []
        why = f"The record puts these at different times: {_named(one.first, one.last)} and {_named(other.first, other.last)}."
        return [finding(line, (0, len(line)), CONTRADICTED, "DATES_DO_NOT_OVERLAP", why, quotes)]
    if not WHILE.search(line) or any(SAYS_SO.search(said) for side in (here, there) for _, said in side):
        return []       # "during my internship" is often how somebody names the job a note belongs to, so without dates it is left to the reader
    return [finding(line, (0, len(line)), INSUFFICIENT, "OVERLAP_NOT_RECORDED", "The record lists these one after the other. It does not say that they happened at the same time.",
                    quotes, firm=_has_length(here[0][1]) and _has_length(there[0][1]))]


# --- this was made with that tool -------------------------------------------------------------------------------------

LEARNING = re.compile(
    r"\b(?:learn(?:ed|t|ing|s)?|taught (?:myself|me)|teaching myself|self[- ]taught|showed me|courses?|class(?:es)?|lessons?|workshops?|webinars?|tutorials?|boot ?camps?|trainings?|trained (?:in|on)|"
    r"certificat\w+|certified|exams?|diploma|degree|studied|studying|modules?|lectures?|seminars?|books? (?:about|on)|knows?|knowledge|familiar|basics|introduction to|beginners?)\b", re.I)
LEARNED_IT = r"\b(?:learn(?:ed|t|ing)?|taught myself|teaching myself|studied|studying|knows?|showed me|familiar with|basics of|introduction to|knowledge of|use[sd]?|using)\s+(?:some |a little |a bit of |basic |the basics of )?{tool}\b|\b{tool}\s+(?:courses?|workshops?|exams?|basics|macros|certificat\w+|trainings?|boot ?camps?|class(?:es)?|tutorials?|lessons?)\b"
USED_IT = re.compile(
    r"\b(?:in|with|using|on|through|via|by)\s+(?:it|this|that|them|these|both)\b|\b(?:used?|using|applied|apply|practi[sc]ed|put)\s+(?:it|this|that|them|these|what I)\b|"
    r"\bthere\b|\b(?:final|course|class|end) project\b|\bfor (?:it|this|the (?:course|class|workshop|training|boot ?camp))\b|\bthe same (?:tool|language|program)\b", re.I)
NAME = r"[A-Z][\w.+#-]*(?:\s+[A-Z][\w.+#-]*){0,2}"
WITH_TOOLS = re.compile(rf"\s*\b(?:in|with|using|on|via)\s+(?P<tools>{NAME}(?:\s*,\s*{NAME})*(?:,?\s+(?:and|&)\s+{NAME})?)")


def _tools(line: str) -> list[tuple[str, tuple[int, int], str]]:
    """Each named thing after "in", "with", "using", "on" or "via", the stretch of the line it belongs to, and the work before it."""
    out = []
    for m in WITH_TOOLS.finditer(line):
        start = clause_around(line, m.start("tools"), m.start("tools") + 1)[0]
        out += [(name.group().rstrip("."), (start, m.start("tools") + name.end()), line[start:m.start()]) for name in re.finditer(NAME, m["tools"])]
    return out


def _is_known(tool: str, naming: list[tuple[Place, str]], is_tool: Callable[[str], bool]) -> bool:
    """A tool or a skill, and not a town: by the list, by its spelling, or because the record says that somebody learned or used it."""
    return is_tool(tool.split()[0]) or bool(re.search(r"\w[A-Z]", tool)) or any(re.search(LEARNED_IT.replace("{tool}", re.escape(tool)), said, re.I) for _, said in naming)


def check_tool_link(line: str, record: Record, acted: Callable[[str], bool], is_tool: Callable[[str], bool]) -> list[Claim]:
    """Work told as made with a tool that the record only names elsewhere. `acted` says whether a word is a verb of something done."""
    told, out = _sentences(record), []
    for tool, span, work in _tools(line):
        verb = re.match(r"\W*([A-Za-z-]+)", work)
        naming = [(place, said) for place, said in told if re.search(rf"(?<![\w-]){re.escape(tool)}(?![\w-])", said)]
        if not naming or not _is_known(tool, naming, is_tool) or not verb or not acted(verb[1].lower()) or LEARNING.search(line[slice(*span)]):
            continue
        about = topic(work) - topic(verb[1])
        elsewhere = [place for place, said in told if about & topic(said)]
        if not elsewhere or any(about & topic(said) for _, said in naming) or any(USED_IT.search(said) for _, said in told):
            continue
        out.append(finding(line, span, INSUFFICIENT, "TOOL_NOT_LINKED", f"The record names {tool} in another place. It does not say that this was done with it.",
                           [Quote.take(record.evidence, *naming[0][0]), Quote.take(record.evidence, *elsewhere[0])], firm=all(LEARNING.search(said) for _, said in naming)))
    return out


# --- this was done then, or there -------------------------------------------------------------------------------------

LESSON = r"(?:courses?|class(?:es)?|lessons?|workshops?|webinars?|seminars?|exams?|tests?|trainings?|talks?|conferences?|fairs?|meet-?ups?|certificates?|licen[cs]es?)"
AN_EVENT = re.compile(     # it has a date and a place of its own. "Worked at a bakery in 2021" and a heading also speak for what follows them
    rf"^\W*(?:I (?:also |then )?)?(?:learn(?:ed|t)\b|taught myself\b|passed\b|won\b|visited\b|graduated\b|(?:took|did|attended|completed|finished|got|earned)\b(?=[^.]*\b{LESSON}\b))", re.I)
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
WHEN = re.compile(rf"\b(?:(?:[Ii]n|[Ss]ince|[Dd]uring|[Oo]ver) )?(?:the )?(?P<when>[Ll]ast (?:year|month|week|spring|summer|autumn|fall|winter)|(?:(?:{MONTHS}|[Ss]pring|[Ss]ummer|[Aa]utumn|[Ff]all|[Ww]inter)(?: of)? )?(?P<year>(?:19|20)\d\d))\b")
WHERE = re.compile(rf"\b(?:[Ii]n|[Aa]t|[Nn]ear) (?:the )?(?P<where>(?!(?:{MONTHS})\b){NAME})")


def check_when_and_where(line: str, record: Record, is_tool: Callable[[str], bool]) -> list[Claim]:
    """"Won a chess cup in Bergen in 2022. Cleaned 40 tanks." does not say when, or where, the tanks were cleaned."""
    told, out = _sentences(record), []
    if any(USED_IT.search(said) or SAYS_SO.search(said) for _, said in told):
        return []
    for kind, m in [("date", m) for m in WHEN.finditer(line)] + [("place", m) for m in WHERE.finditer(line)]:
        name = (m["year"] or m["when"]) if kind == "date" else m["where"].rstrip(".")
        about = topic(line[:m.start()] + " " + line[m.end():]) - topic(m.group())
        naming = [(place, said) for place, said in told if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", said, re.I)]
        home = [(place, said) for place, said in told if about & topic(said)]
        if kind == "place" and _is_known(name, naming, is_tool):
            continue
        if naming and home and all(AN_EVENT.match(said) and not about & topic(said) for _, said in naming) and not any(WHEN.search(said) if kind == "date" else WHERE.search(said) for _, said in home):
            out.append(finding(line, (m.start(), m.start() + len(m.group().rstrip("."))), INSUFFICIENT, "BELONGS_TO_ANOTHER_ITEM", f"The record gives this {kind} for something else, and none for this.",
                               [Quote.take(record.evidence, *naming[0][0]), Quote.take(record.evidence, *home[0][0])]))
    return out


# --- this happens so often --------------------------------------------------------------------------------------------

EVERY = {"daily": "day", "nightly": "day", "night": "day", "weekly": "week", "fortnightly": "fortnight", "monthly": "month", "quarterly": "quarter", "yearly": "year", "annual": "year", "annually": "year"}
OFTEN = re.compile(rf"\b(?P<word>{'|'.join(w for w in EVERY if w != 'night')})\b|\b(?:every|each|once an?)\s+(?P<unit>day|night|week|fortnight|month|quarter|year)\b|\b(?:(?:every|each)\s+(?:{WEEKDAY})|(?:{WEEKDAY})s)\b(?!['’])", re.I)
NOT_SO_PLAIN = re.compile(rf"\b(?:every|each)\s+(?:other|second|third|fourth|fifth|two|three|four|five|six|few|\d+)\b|\b(?:first|second|third|fourth|last)\s+(?:{WEEKDAY})\b|\bof\s+(?:the|each|every)\s+month\b|\btimes\b|\btwice\b", re.I)


def _often(text: str) -> dict[str, re.Match[str]]:
    """How often a sentence says something happens: "Wednesdays" is every week."""
    found = {}
    for m in OFTEN.finditer(text):
        named = (m["word"] or m["unit"] or "week").lower()
        found.setdefault(EVERY.get(named, named), m)
    return found


def check_how_often(line: str, record: Record) -> list[Claim]:
    """"A monthly class" for a class on Wednesdays."""
    out = []
    for period, m in _often(line).items():
        start, end = clause_around(line, *m.span())
        if any(q.rate for q in qty.extract(line[start:end])):          # "60 calls a day" is a number, and numbers are compared elsewhere
            continue
        named = {concept(word) for word in qty.noun_phrase(line, m.end(), end)}        # the report in "the annual report of a club"
        homes = [(place, said) for place, said in _homes(line[start:m.start()] + " " + line[m.end():end], record) if not named or named & topic(said)]
        told = [(place, _often(said)) for place, said in homes]
        if any(NOT_SO_PLAIN.search(said) for _, said in homes) or not any(often for _, often in told) or any(period in _often(said) for _, said in _sentences(record)):
            continue
        place, often = next((place, often) for place, often in told if often)
        other, where = next(iter(often.items()))
        out.append(finding(line, m.span(), CONTRADICTED, "HOW_OFTEN_CHANGED", f"The record says “{where.group()}”, which is once a {other}. The line says once a {period}.", [Quote.take(record.evidence, *place)], firm=False))
    return out


def statement(doubt: Claim, line: str) -> str | None:
    """What has to follow from the record before one of these doubts is settled, as a sentence of its own."""
    if doubt.reason_code == "OVERLAP_NOT_RECORDED" and (parts := halves(line)):
        return f"{parts[0][:1].upper()}{parts[0][1:]} at the same time as {parts[1]}."
    if doubt.reason_code == "TOOL_NOT_LINKED":
        tool, _, work = next(row for row in _tools(line) if row[1] == (doubt.start, doubt.end))
        return f"{tool} was the tool with which I {work[:1].lower()}{work[1:].strip()}."
    return None
