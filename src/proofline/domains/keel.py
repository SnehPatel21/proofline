"""Typed checks for Keel: is this the right call, and does the sentence match what came back?"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import time, timedelta
from typing import Any

from .. import quantity as qty
from ..evidence import AMENDED, REPLACES, Record
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..text import sentences, stem, tokens
from . import resume
from .keel_time import Plant, Window, fixed_offset, window
from .keel_tools import ASSET, catalog, parse_time, requested_assets, validate

MAPS = re.compile(r"(?P<phrase>[A-Za-z][\w ,]*?)\s+(?:maps to|is a synonym of|is the synonym of)\s+(?P<code>[a-z][a-z0-9_]+)", re.I)
IS_ASSET = re.compile(rf"\b(?P<alias>the [\w ]+?)\s+is\s+(?P<id>{ASSET.pattern})", re.I)
RESPECTIVE = re.compile(rf"aliases for (?P<names>[\w ]+? and [\w ]+?) are (?P<ids>{ASSET.pattern} and {ASSET.pattern})", re.I)
ONLY_ASSET = re.compile(rf"(?P<id>{ASSET.pattern}) is the only (?:asset|boiler|reactor|equipment)", re.I)
CONTEXT = re.compile(r"\bmaps? to\b|\bsynonym\b|\bclock:|\bplant timezone\b|\baliases?\b|\bassets:|\bsite list\b|^\s*tool result", re.I)
SHIFT_ROW = re.compile(r"\b(night|morning|evening|day|afternoon) shift runs (\d{1,2}:\d{2}) to (\d{1,2}:\d{2})", re.I)
CLOCK = re.compile(r"\bclock:\s*(\d{4}-\d\d-\d\dT[\d:]+(?:Z|[+-]\d\d:\d\d))", re.I)
ZONE = re.compile(r"\bUTC\s*([+-]\d\d:\d\d)")


@dataclass
class Site:
    """What is known about the plant when the question arrives."""
    plant: Plant = field(default_factory=Plant)
    aliases: dict[str, set[str]] = field(default_factory=dict)      # phrase -> asset codes
    parameters: dict[str, set[str]] = field(default_factory=dict)   # phrase -> parameter codes
    only_asset: str | None = None
    codes: set[str] = field(default_factory=set)

    @classmethod
    def from_text(cls, docs: dict[str, str]) -> Site:
        site = cls()
        for body in docs.values():
            for a, b in sentences(body):
                line = body[a:b]
                for m in MAPS.finditer(line):
                    for phrase in re.split(r",\s*(?:also called\s+)?", m["phrase"]):
                        phrase = re.sub(r"^(?:and|also called)\s+", "", phrase.strip(), flags=re.I).lower()
                        if phrase:
                            site.parameters.setdefault(phrase, set()).add(m["code"])
                for m in IS_ASSET.finditer(line):
                    site.aliases.setdefault(m["alias"].lower().removeprefix("the "), set()).add(m["id"].upper())
                if m := RESPECTIVE.search(line):
                    names, ids = m["names"].split(" and "), [i.group().upper() for i in ASSET.finditer(m["ids"])]
                    for name, code in zip(names, ids):
                        site.aliases.setdefault(name.strip().lower(), set()).add(code)
                if m := ONLY_ASSET.search(line):
                    site.only_asset = m["id"].upper()
                if m := CLOCK.search(line):
                    site.plant.clock = parse_time(m[1])
                    site.plant.zone = site.plant.zone or site.plant.clock.tzinfo
                if m := ZONE.search(line):
                    site.plant.zone = fixed_offset(m[1])
                for m in SHIFT_ROW.finditer(line):
                    site.plant.shifts[m[1].lower()] = (time.fromisoformat(m[2].zfill(5)), time.fromisoformat(m[3].zfill(5)))
                site.codes |= set(re.findall(r"\b[a-z]+(?:_[a-z0-9]+)+\b", line)) - set(catalog()) - {
                    p for t in catalog().values() for p in t["parameters"]["properties"]}
        return site


def find_question(docs: dict[str, str]) -> str | None:
    """The user's request is the first document that is not reference data."""
    return next((s for s, body in docs.items() if body.strip() and not CONTEXT.search(body)), None)


def wanted_assets(question: str, site: Site) -> tuple[set[str], str]:
    """Asset codes the question can mean, and how that was decided."""
    if ids := requested_assets(question):
        return set(ids), "named in the question"
    low = question.lower()
    for alias, codes in sorted(site.aliases.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"\b{re.escape(alias)}\b", low):
            return codes, f"'{alias}' in the question"
    if site.only_asset:
        return {site.only_asset}, "the only asset that records this"
    return set(), "not stated"


def wanted_parameters(question: str, site: Site) -> tuple[set[str], str]:
    low = " ".join(t.low for t in tokens(question))
    hits: dict[str, set[str]] = {}
    for phrase, codes in site.parameters.items():
        flat = " ".join(t.low for t in tokens(phrase))
        if re.search(rf"\b{re.escape(flat)}\b", low):
            hits[flat] = codes
    if not hits:  # the words of a phrase in any order: "hot is the feedwater" has no phrase, "oxygen in the flue gas" does
        asked = {stem(t.text) for t in tokens(question)}
        for phrase, codes in site.parameters.items():
            if {stem(t.text) for t in tokens(phrase)} <= asked:
                hits[phrase] = codes
    if hits:
        longest = {p: c for p, c in hits.items() if not any(p != q and re.search(rf"\b{re.escape(p)}\b", q) for q in hits)}
        return set().union(*longest.values()), "mapped by " + ", ".join(f"'{p}'" for p in longest)
    asked = {stem(t.text) for t in tokens(question)}
    alike = {c for c in site.codes if {stem(p) for p in c.split("_")} & asked}
    exact = {c for c in alike if {stem(p) for p in c.split("_")} <= asked}
    if len(exact) == 1:
        return exact, "the code's own words"
    return (alike, "a partial name") if len(alike) > 1 else (set(), "not stated")


POINT = re.compile(r"\b(?:latest|newest|current(?:ly)?|right now|at the moment|at present|most recent|now|just now)\b", re.I)
SERIES = re.compile(r"\b(?:trend|plot|graph|chart|hour by hour|hourly|daily|day by day|raw|over the (?:last|past)|through(?:out)?|every hour|shift by shift|by shift)\b", re.I)
INTENTS: list[tuple[re.Pattern[str], str]] = [(re.compile(p, re.I), tool) for p, tool in [
    (r"\b(?:bypass\w*|overrides?|inhibits?|forces?)\b.*\b(?:past|expired|beyond|overdue|should have been restored)\b", "list_expired_overrides"),
    (r"\b(?:bypass\w*|overrides?|inhibits?)\b", "list_active_overrides"),
    (r"\bproof tests?\b|\bSIFs?\b", "list_overdue_proof_tests"),
    (r"\bdeviations?\b", "list_open_deviations"),
    (r"\brounds?\b.*\b(?:missed|not done|not completed|skipped|weren't)\b|\bmissed\b.*\brounds?\b", "find_missed_rounds"),
    (r"\b(?:back-?dat\w+|recorded late|late entries)\b", "list_late_entries"),
    (r"\b(?:breach\w*|out[- ]of[- ](?:range|limits?))\b", "list_out_of_range"),
]]
GRAIN = [(r"\bhour(?:ly| by hour)\b|\bevery hour\b", "hour"), (r"\bdaily\b|\bday by day\b", "day"), (r"\bweekly\b", "week"),
         (r"\bby shift\b|\bshift by shift\b", "shift"), (r"\braw\b", "raw"), (r"\bmonthly\b", "month")]


def wanted_tool(question: str) -> str | None:
    for pattern, tool in INTENTS:
        if pattern.search(question):
            return tool
    if SERIES.search(question):
        return "get_parameter_trend"
    if POINT.search(question):
        return "get_latest_reading"
    return None


def check_call(proposal: dict[str, Any], record: Record, question: str | None = None, site: Site | None = None) -> list[Claim]:
    """Each argument is a separate claim, so a right tool cannot hide a wrong boiler."""
    tool, args = proposal.get("tool", ""), proposal.get("args") or {}
    out: list[Claim] = []

    def add(slot: str, verdict: str, code: str, why: str, quotes: list[Quote] | None = None, rule: str = "") -> None:
        shown = tool if slot == "tool" else f"{slot} = {args.get(slot)}"
        out.append(Claim(shown, verdict, code, why, quotes or [], decided_by=f"rules/{rule or slot}"))

    source = None
    if question is None:
        source = find_question(record.trusted)
        if source is None:
            add("tool", INSUFFICIENT, "NO_REQUEST", "No user request is on the record.")
            return out
        question = record.trusted[source]
        if source not in record.citations:
            add("tool", INSUFFICIENT, "CITATION_DOES_NOT_COVER", f"The request itself ({source}) is not cited.", rule="citations")
    asked = [Quote.take(record.evidence, source, 0, len(record.evidence[source]))] if source else []
    site = site or Site.from_text(record.trusted)

    schema = validate(tool, args)
    if not schema.ok:
        verdict = INSUFFICIENT if schema.code == "MISSING_ARGUMENT" else CONTRADICTED
        add("tool", verdict, schema.code or "BAD_ARGUMENTS", schema.message, rule="schema")

    expected = wanted_tool(question)
    if expected and tool in catalog():
        same = expected == tool
        add("tool", SUPPORTED if same else CONTRADICTED, "TOOL_AGREES" if same else "WRONG_TOOL",
            f"The wording asks for {expected}.", asked)

    properties = catalog().get(tool, {}).get("parameters", {}).get("properties", {})
    if "asset_code" in args or ("asset_code" in catalog().get(tool, {}).get("parameters", {}).get("required", [])):
        assets, how = wanted_assets(question, site)
        given = str(args.get("asset_code", "")).upper()
        if len(assets) != 1:
            why = "The request does not say which asset." if not assets else f"More than one asset is possible: {', '.join(sorted(assets))}."
            add("asset_code", INSUFFICIENT, "ASSET_AMBIGUOUS", why, asked)
        else:
            right = given in assets
            add("asset_code", SUPPORTED if right else CONTRADICTED, "ASSET_AGREES" if right else "WRONG_ASSET",
                f"{next(iter(assets))}: {how}.", asked)
    elif "asset_code" in properties and requested_assets(question):
        add("asset_code", INSUFFICIENT, "ASSET_DROPPED", "The request names an asset and the call leaves it out.", asked)

    if "parameter_code" in args:
        codes, how = wanted_parameters(question, site)
        if len(codes) == 1:
            right = args["parameter_code"] in codes
            add("parameter_code", SUPPORTED if right else CONTRADICTED, "PARAMETER_AGREES" if right else "WRONG_PARAMETER",
                f"{next(iter(codes))}: {how}.", asked)
        elif codes:
            add("parameter_code", INSUFFICIENT, "PARAMETER_AMBIGUOUS", f"Several parameters fit: {', '.join(sorted(codes))}.", asked)

    if "from" in args and "to" in args:
        check_window(question, site.plant, args, add, asked)
    if "granularity" in args:
        grain = next((g for p, g in GRAIN if re.search(p, question, re.I)), None)
        if grain:
            right = grain == args["granularity"]
            add("granularity", SUPPORTED if right else CONTRADICTED, "GRANULARITY_AGREES" if right else "WRONG_GRANULARITY",
                f"The request asks for {grain} buckets.", asked)
    for slot in ("breach_level", "classification", "status"):
        allowed = properties.get(slot, {}).get("enum", [])
        named = [v for v in allowed if re.search(rf"\b{v.replace('_', ' ')}\b", question, re.I)]
        if len(named) == 1 and slot in properties:
            if slot not in args:
                add(slot, INSUFFICIENT, "FILTER_DROPPED", f"The request asks for {named[0]} only.", asked)
            else:
                right = args[slot] == named[0]
                add(slot, SUPPORTED if right else CONTRADICTED, "FILTER_AGREES" if right else "WRONG_FILTER",
                    f"The request asks for {named[0]}.", asked)
    return out


def check_window(question: str, plant: Plant, args: dict[str, Any], add: Any, asked: list[Quote]) -> None:
    wanted: Window | None = window(question, plant)
    start, end = parse_time(args["from"]), parse_time(args["to"])
    if wanted is None:
        if POINT.search(question) and not SERIES.search(question):
            return  # a point question needs no window; the tool check already covers it
        add("from", INSUFFICIENT, "WINDOW_NOT_STATED", "The request gives no time window.", asked, "window")
    elif not wanted.known:
        add("from", INSUFFICIENT, "WINDOW_NOT_ESTABLISHED", wanted.problem, asked, "window")
    elif start is None or end is None or start.tzinfo is None or end.tzinfo is None:
        return  # the schema check has already refused it
    else:
        right = start == wanted.start and end == wanted.end
        shown = f"{wanted.start.isoformat()} to {wanted.end.isoformat()} ({wanted.basis})"
        add("from", SUPPORTED if right else CONTRADICTED, "WINDOW_AGREES" if right else "WRONG_WINDOW", f"Expected {shown}.", asked, "window")


# --- sentences written about tool results -------------------------------------------------------------------

NOW_WORDS = re.compile(r"\b(?:currently|right now|at the moment|at present|now)\b", re.I)
NO_VALUE = re.compile(r"\bvalue null\b|\bNO_DATA\b|\bno (?:data|value|reading)\b", re.I)
BAD_QUALITY = re.compile(r"\bBAD_QUALITY\b|\btransmitter offline\b|\bquality BAD\b", re.I)
FLAGGED = re.compile(r"\b(?:bad quality|flagged|offline|unreliable|not reliable|suspect)\b", re.I)
TRUNCATED = re.compile(r"\btruncated true\b", re.I)
OBSERVED = re.compile(r"observed (\d{4}-\d\d-\d\dT[\d:]+(?:Z|[+-]\d\d:\d\d))")
LIMITS = re.compile(r"\b(alert|action|spec) limit (?:is )?(\d+(?:\.\d+)?)", re.I)
STALE_AFTER = re.compile(r"older than (\w+) (minute|hour|day)s?", re.I)


def check_sentence(proposal: str, record: Record) -> list[Claim]:
    out: list[Claim] = []
    whole = (0, len(proposal))
    cited = record.cited
    text = " ".join(cited.values())
    everything = " ".join(record.trusted.values())

    def add(verdict: str, code: str, why: str, pattern: re.Pattern[str] | None = None, span: tuple[int, int] = whole) -> None:
        quotes = resume.search(record, pattern) if pattern else []
        out.append(resume.claim(proposal, *span, verdict, code, why, quotes))

    values = [q for q in qty.extract(proposal)]
    measured = [q for q in values if q.dimension not in ("calendar", "times")]

    if NO_VALUE.search(text) and measured and not NO_VALUE.search(proposal):
        add(CONTRADICTED, "MISSING_REPORTED_AS_VALUE", "The tool returned no value. Missing is not zero.", NO_VALUE)
        return out
    if BAD_QUALITY.search(text) and measured and not FLAGGED.search(proposal):
        add(INSUFFICIENT, "BAD_QUALITY_VALUE", "The value is flagged as bad quality, so it cannot support this sentence.", BAD_QUALITY)
        return out
    if TRUNCATED.search(text) and any(q.bound == "=" for q in values) and not re.search(r"\bat least\b|\btruncated\b", proposal, re.I):
        add(INSUFFICIENT, "RESULT_TRUNCATED", "The list was cut off, so its length is only a lower bound.", TRUNCATED)
        return out
    clock, seen, limit = CLOCK.search(everything), OBSERVED.search(text), STALE_AFTER.search(everything)
    if NOW_WORDS.search(proposal) and clock and seen:
        age = parse_time(clock[1]) - parse_time(seen[1])
        allowed = timedelta(hours=1)
        if limit:
            count = float(limit[1]) if limit[1].isdigit() else qty.number_from_words(limit[1])
            allowed = timedelta(**{limit[2].lower() + "s": count})
        if age > allowed:
            add(CONTRADICTED, "STALE_REPORTED_AS_CURRENT", f"The reading is {age} old.", OBSERVED)
            return out

    if m := re.search(r"\b(?:breached|above|over|exceed\w*|past)\b.{0,12}\b(alert|action|spec) limit", proposal, re.I):
        limits = {k.lower(): float(v) for k, v in LIMITS.findall(text)}
        readings = [q for q in qty.extract(proposal) if q.dimension == "pressure" or q.dimension == "temperature" or q.dimension == "count"]
        if m[1].lower() in limits and readings:
            reading = qty.leading_number(readings[0])
            if reading <= limits[m[1].lower()]:
                add(CONTRADICTED, "LIMIT_NOT_BREACHED", f"The {m[1].lower()} limit is {limits[m[1].lower()]:g}.", LIMITS, m.span())

    # A replaced or amended value may be described as such, but not reported as the reading.
    amended = [q for body in record.facts.values() for a, b in sentences(body) if AMENDED.search(body[a:b])
               for q in qty.extract(body[a:b] if not re.search(r"\blater marked\b", body[a:b]) else re.split(r"\breplaced by\b", body[a:b])[0])]
    amended += [q for old in record.superseded for q in qty.extract(record.facts[old])]
    for q in measured:
        hit = [a for a in amended if a.value and qty.close(qty.leading_number(a), qty.leading_number(q))]
        if hit and not re.search(r"\b(?:amended|originally|before correction)\b", proposal, re.I):
            add(CONTRADICTED, "USES_SUPERSEDED_VALUE", "This value was amended and must not be reported as valid.", AMENDED, (q.start, q.end))
            return out

    rows = _rows(cited)
    named = [m.group().upper() for m in ASSET.finditer(proposal)]
    if aggregate := _aggregate(proposal, rows, measured):
        out.append(aggregate)
    elif measured and rows:
        out += _match_rows(proposal, rows, named, measured, record)
    out += [c for c in resume.check_conflicts(proposal, record)] or _sensor_conflict(proposal, record)
    out += resume.check_causation(proposal, record)
    out += resume.check_superseded(proposal, record)
    return out


@dataclass(frozen=True)
class Row:
    asset: str
    values: tuple[qty.Quantity, ...]
    source: str
    start: int
    end: int
    text: str


def _rows(docs: dict[str, str]) -> list[Row]:
    rows = []
    for source, body in docs.items():
        for a, b in sentences(body):
            line = body[a:b]
            assets = [m.group().upper() for m in ASSET.finditer(line)]
            # "value 9.2, unit bar" is the same reading as "9.2 bar"
            joined = re.sub(r"value (-?[\d.]+), unit (\S+?)(?=[,.\s])", r"value \1 \2", line)
            values = tuple(q for q in qty.extract(joined, source) if q.dimension not in ("calendar",))
            if values:
                rows.append(Row(assets[0] if assets else "", values, source, a, b, line))
    return rows


AGGREGATES = [(re.compile(r"\baverag\w+|\bmean\b", re.I), "average"), (re.compile(r"\b(?:peak\w*|highest|maximum|max)\b", re.I), "maximum"),
              (re.compile(r"\b(?:lowest|minimum|min)\b", re.I), "minimum")]


def _aggregate(proposal: str, rows: list[Row], measured: list[qty.Quantity]) -> Claim | None:
    name = next((n for p, n in AGGREGATES if p.search(proposal)), None)
    series = max(rows, key=lambda r: len(r.values), default=None)
    if not name or not series or len(series.values) < 3 or not measured:
        return None
    numbers = [qty.leading_number(q) for q in series.values]
    dropped = [float(x) for row in rows for x in re.findall(r"\b(\d+(?:\.\d+)?) reading was later marked AMENDED", row.text)]
    kept = [n for n in numbers if n not in dropped]
    actual = {"average": sum(kept) / len(kept), "maximum": max(kept), "minimum": min(kept)}[name]
    said = [q for q in measured if q.dimension != "count"] or measured
    right = any(qty.close(qty.leading_number(q), actual) for q in said)
    return resume.claim(proposal, said[0].start, said[0].end, SUPPORTED if right else CONTRADICTED,
                        "AGGREGATE_AGREES" if right else "WRONG_AGGREGATE", f"The {name} of {kept} is {actual:g}.")


def _match_rows(proposal: str, rows: list[Row], named: list[str], measured: list[qty.Quantity], record: Record) -> list[Claim]:
    out = []
    for q in measured:
        before = [m for m in ASSET.finditer(proposal)]
        # The asset a value belongs to is the nearest one after it, or the only one in the sentence.
        after = [m.group().upper() for m in before if m.start() >= q.end]
        owner = named[0] if len(set(named)) == 1 else (after[0] if after else (named[-1] if named else ""))
        mine = [r for r in rows if not owner or r.asset in ("", owner)]
        same = [(r, v) for r in mine for v in r.values if v.dimension == q.dimension]
        hits = [(r, v) for r, v in same if qty.satisfies(q, v.value)]
        moved = [(r, c) for r in mine for c in qty.changes(r.text) if qty.close(abs(c.after.value - c.before.value), q.value, 0.02)]
        if hits or moved:
            row = (hits or moved)[0][0]
            out.append(resume.claim(proposal, q.start, q.end, SUPPORTED, "READING_AGREES", "The value is in the tool result.",
                                    [Quote.take(record.evidence, row.source, row.start, row.end)]))
            continue
        theirs = [r for r in rows if r.asset and r.asset != owner and any(v.dimension == q.dimension and qty.close(v.value, q.value) for v in r.values)]
        relabelled = [(r, v) for r in mine for v in r.values if v.dimension != q.dimension and qty.leading_number(v) == qty.leading_number(q)]
        if theirs:
            verdict, code, why, row = CONTRADICTED, "WRONG_ASSET", f"{q.shown} was read on {theirs[0].asset}.", theirs[0]
        elif relabelled and q.dimension != "count":
            verdict, code, why, row = CONTRADICTED, "UNIT_CHANGED", f"The result says {relabelled[0][1].shown}.", relabelled[0][0]
        elif same:
            verdict, code, why, row = CONTRADICTED, "VALUE_MISMATCH", f"The result says {same[0][1].shown}, not {q.shown}.", same[0][0]
        else:
            continue
        out.append(resume.claim(proposal, q.start, q.end, verdict, code, why, [Quote.take(record.evidence, row.source, row.start, row.end)]))
    return out


def _sensor_conflict(proposal: str, record: Record) -> list[Claim]:
    rows = _rows(record.trusted)
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            stamp = lambda r: set(re.findall(r"\b\d{1,2}:\d{2}\b", r.text))  # noqa: E731
            if a.source == b.source or not a.asset or a.asset != b.asset or not stamp(a) & stamp(b):
                continue
            if REPLACES.search(record.facts[a.source] + record.facts[b.source]) or record.superseded:
                continue
            for q in a.values:
                for r in b.values:
                    if q.dimension == r.dimension and not qty.close(q.value, r.value):
                        return [resume.claim(proposal, 0, len(proposal), INSUFFICIENT, "SOURCES_DISAGREE",
                                             f"{a.source} says {q.shown} and {b.source} says {r.shown} for the same moment.",
                                             [Quote.take(record.evidence, a.source, a.start, a.end), Quote.take(record.evidence, b.source, b.start, b.end)])]
    return []


def check(proposal: Any, record: Record) -> list[Claim]:
    if isinstance(proposal, dict):
        return check_call(proposal, record)
    return check_sentence(proposal, record)



