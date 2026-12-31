"""Is this the tool call the operator asked for?

`Site` holds what the reference data says about the plant. The `wanted_*` functions say what the wording of a request
settles by itself: the tool, the asset, the measurement, the window, the filters. Whatever the wording leaves open they
leave open too. `check_call` compares a proposed call with that, one slot at a time, so a right tool cannot hide a
wrong boiler. The binder in keel_agent fills a call in from the same reading.
"""
from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..evidence import Record
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..quantity import RANKS, SMALL, WORDS, number_from_words
from ..text import STOP, sentences, stem, tokens
from .keel_time import Plant, Window, fixed_offset, lateness, minutes, window
from .keel_tools import ASSET, FORBIDDEN, bad_value, catalog, parse_time, requested_assets, validate

UUID = re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.I)
CODE = re.compile(r"\b[a-z]+(?:_[a-z0-9]+)+\b")
MAPS = re.compile(r"(?P<phrase>[A-Za-z][\w ,]{0,120}?)\s+(?:maps to|is a synonym of|is the synonym of)\s+(?P<code>[a-z][a-z0-9_]+)", re.I)
IS_ASSET = re.compile(rf"(?:^|[,;:]\s*|\band\s+)(?P<alias>[A-Za-z][\w ]{{0,60}}?)\s+is\s+(?P<id>{ASSET.pattern})", re.I)
RESPECTIVE = re.compile(rf"aliases for (?P<names>[\w ]{{1,60}}? and [\w ]{{1,60}}?) are (?P<ids>{ASSET.pattern} and {ASSET.pattern})", re.I)
ASSET_ROW = re.compile(rf"^\W*(?P<id>{ASSET.pattern}):\s*(?P<names>[A-Za-z][\w ,]*)$", re.I)
CODE_ROW = re.compile(r"^\W*(?P<code>[a-z]+(?:_[a-z0-9]+)+):\s*(?P<names>[A-Za-z][\w ,]*)")
RECORDED_ON = re.compile(rf"\brecorded (?:only )?on (?P<ids>{ASSET.pattern}(?:,\s*{ASSET.pattern})*)\W*$", re.I)     # belongs to the row before it
ONLY_ASSET = re.compile(rf"(?P<id>{ASSET.pattern}) is the only (?:asset|boiler|reactor|equipment|machine|unit)\b(?P<scope>[^.;]*)", re.I)
LIMITED_TO = re.compile(r"\b(?:with|that|which|where|having|fitted|records?|measur\w+)\b", re.I)
CONTEXT = re.compile(r"\bmaps? to\b|\bsynonym\b|\bclock:|\bplant timezone\b|\baliases?\b|\bassets:|\bparameters:|\bsite list\b|^\s*tool result", re.I)
ASKS = re.compile(r"\?|^\W*(?:please\s+)?(?:show|list|give|plot|compare|find|get|tell|which|what|how|who|is|are|do|did|can|could|latest|raw|hourly|daily)\b", re.I)
SHIFT_ROW = re.compile(r"\b(\w+)(?:\s+shift)?(?:\s+(?:runs|is|goes|starts))?(?:\s+from)?\s+(\d{1,2}:\d\d)\s*(?:to|until|-|–)\s*(\d{1,2}:\d\d)", re.I)
CLOCK = re.compile(r"\bclock:\s*(\d{4}-\d\d-\d\dT[\d:.]+(?:Z|[+-]\d\d:\d\d))", re.I)
TIMEZONE = re.compile(r"\btime ?zone\b", re.I)
OFFSET = re.compile(r"\bUTC\s*([+-]\d\d:?\d\d)")
REGION = re.compile(r"\b[A-Z][A-Za-z]+(?:/[A-Z][A-Za-z_]+){1,2}\b")


@dataclass
class Site:
    """What the reference data says about the plant."""
    plant: Plant = field(default_factory=Plant)
    aliases: dict[str, set[str]] = field(default_factory=dict)          # phrase -> asset codes
    parameters: dict[str, set[str]] = field(default_factory=dict)       # phrase -> parameter codes
    only: dict[str, set[str]] = field(default_factory=dict)             # the only asset -> what it alone records, empty for everything
    codes: set[str] = field(default_factory=set)

    @classmethod
    def from_text(cls, docs: dict[str, str]) -> Site:
        site, clocks, shifts, alone = cls(), set(), {}, []
        for body in docs.values():
            before, row = "", None
            for a, b in sentences(body):
                line = body[a:b]
                site._names(line)
                site.codes |= set(CODE.findall(line)) - set(catalog()) - FORBIDDEN - ARGUMENTS
                if m := ONLY_ASSET.search(line):
                    alone.append((m["id"].upper(), m["scope"], before))
                row = m["code"] if (m := CODE_ROW.match(line)) else row
                if row and (m := RECORDED_ON.search(line)) and len(homes := ASSET.findall(m["ids"])) == 1:
                    site.only.setdefault(homes[0].upper(), set()).add(row)
                clocks |= {(m[1], parse_time(m[1])) for m in CLOCK.finditer(line)}
                if TIMEZONE.search(line):
                    site._zone(line)
                if "shift" in line.lower():
                    for m in SHIFT_ROW.finditer(line):
                        shifts.setdefault(m[1].lower(), set()).add((m[2], m[3]))
                before = line
        site._clock(clocks)
        for found in alone:         # after the last sentence, when every name is known
            site._only(*found)
        for name, times in shifts.items():
            try:
                begin, end = next(iter(times))
                if len(times) == 1:     # two different rows for one shift: neither can be trusted
                    site.plant.shifts[name] = (minutes(begin), minutes(end))
            except ValueError:
                continue
        return site

    def _names(self, line: str) -> None:
        def name(table: dict[str, set[str]], phrases: str, code: str) -> None:
            for phrase in re.split(r",\s*", phrases):
                phrase = re.sub(r"^(?:(?:and|also|called|the)\s+)+", "", phrase.strip(), flags=re.I).lower()
                if phrase:
                    table.setdefault(phrase, set()).add(code)

        low = line.lower()
        if "maps to" in low or "synonym of" in low:
            for m in MAPS.finditer(line):
                name(self.parameters, m["phrase"], m["code"])
        if m := CODE_ROW.match(line):
            name(self.parameters, m["names"], m["code"])
        if not ASSET.search(line):
            return
        for m in IS_ASSET.finditer(line):
            name(self.aliases, m["alias"], m["id"].upper())
        if m := ASSET_ROW.match(line):
            name(self.aliases, m["names"], m["id"].upper())
        if m := RESPECTIVE.search(line):
            for phrase, code in zip(m["names"].split(" and "), ASSET.finditer(m["ids"]), strict=False):
                name(self.aliases, phrase, code.group().upper())

    def _only(self, code: str, scope: str, before: str) -> None:
        """"The only boiler with a drum level sensor" says nothing about steam pressure."""
        said = scope if not re.search(r"\b(?:it|them|this|these)\b", scope) else before
        about = {c for phrase, codes in self.parameters.items() if re.search(rf"\b{re.escape(phrase)}\b", said.lower()) for c in codes} | (set(CODE.findall(said)) & self.codes)
        if about or not LIMITED_TO.search(scope):
            self.only[code] = about

    def _zone(self, line: str) -> None:
        try:
            if m := OFFSET.search(line):
                self.plant.zone = fixed_offset(m[1])
            elif m := REGION.search(line):
                self.plant.zone = ZoneInfo(m.group())
            elif re.search(r"\b(?:UTC|GMT)\b(?! offset)", line):
                self.plant.zone = fixed_offset("+00:00")
            else:
                self.plant.problem = "The plant timezone on the record is not one that can be used. A UTC offset would settle it."
        except (ZoneInfoNotFoundError, ValueError):
            self.plant.problem = "The plant timezone on the record is not known. A UTC offset would settle it."

    def _clock(self, clocks: set[tuple[str, Any]]) -> None:
        if len({moment for _, moment in clocks}) > 1 or any(moment is None for _, moment in clocks):
            self.plant.problem = "The clock on the record is not one valid time."
        elif clocks:
            text, self.plant.clock = next(iter(clocks))
            # A clock in plant time tells the timezone too. A clock that ends in Z does not say where the plant is.
            if self.plant.zone is None and not self.plant.problem and not text.upper().endswith("Z"):
                self.plant.zone = self.plant.clock.tzinfo

    def names(self) -> set[tuple[str, str]]:
        """Every measurement with every phrase it goes by."""
        return {(code, code.replace("_", " ")) for code in self.codes} | {(code, phrase) for phrase, codes in self.parameters.items() for code in codes}

    def masked(self, request: str) -> str:
        """The request with the names of equipment and measurements blanked: the "raw" in "raw water flow" asks for nothing."""
        names = sorted({*self.aliases, *self.parameters, *self.codes, *(c.replace("_", " ") for c in self.codes)}, key=len, reverse=True)
        known = "|".join([UUID.pattern, ASSET.pattern, CODE.pattern, *(rf"\b{re.escape(n)}\b" for n in names)])
        return re.sub(known, lambda m: " " * len(m.group()), request, flags=re.I)


ARGUMENTS = {name for tool in catalog().values() for name in tool["parameters"]["properties"]}


def find_question(docs: dict[str, str]) -> str | None:
    """The request is the first document that is not reference data. One that asks beats one that only states something."""
    found = [source for source, body in docs.items() if body.strip() and not CONTEXT.search(body)]
    return next((source for source in found if ASKS.search(docs[source])), found[0] if found else None)


# --- what the wording settles -------------------------------------------------------------------------------

def _numbered(request: str, aliases: dict[str, set[str]]) -> str:
    """"The third boiler" and "boiler three" are boiler 3, when the plant has a boiler 3."""
    low = request.lower()
    low = re.sub(rf"\b(?P<rank>{'|'.join(RANKS)})\s+(?P<thing>[a-z]+)\b", lambda m: name if (name := f"{m['thing']} {RANKS[m['rank']]}") in aliases else m.group(), low)
    return re.sub(rf"\b(?P<thing>[a-z]+)\s+(?P<n>{'|'.join(SMALL)})\b", lambda m: name if (name := f"{m['thing']} {SMALL[m['n']]}") in aliases else m.group(), low)


def wanted_assets(request: str, site: Site, parameters: set[str] | None = None) -> tuple[set[str], str]:
    """Asset codes the request can mean, and how that was decided. Two codes are two requests, or an open question."""
    found, how, low = set(requested_assets(request)), [], _numbered(request, site.aliases)
    if found:
        how.append("named in the request")
    for alias in sorted(site.aliases, key=len, reverse=True):
        if re.search(rf"\b{re.escape(alias)}\b", low):
            low = re.sub(rf"\b{re.escape(alias)}\b", lambda m: " " * len(m.group()), low)
            if not site.aliases[alias] <= found:
                how.append(f"'{alias}' in the request")
            found |= site.aliases[alias]
    if found:
        return found, " and ".join(how)
    alone = [code for code, records in site.only.items() if not records or (parameters and parameters <= records)]
    return (set(alone), "the only asset that records this") if len(alone) == 1 else (set(), "not stated")


EQUIPMENT = {stem(w) for w in ("boiler", "reactor", "plant", "asset", "unit", "equipment", "main")}     # says where, not what
LONG_FORM = {"temp": "temperature", "temps": "temperature", "press": "pressure", "lvl": "level", "amp": "current", "amps": "current", "curr": "current"}


KINDS = {stem(w): w for w in ("pressure", "temperature", "level", "flow", "oxygen", "vibration", "speed", "conductivity")} | {stem(w): "temperature" for w in ("hot", "hotter", "cold", "colder", "warm")}


OFFERED = KINDS | {stem(w): w for w in ("current", "power", "torque", "density", "humidity", "weight")}      # "current" in a request may mean "now"


def name_words(text: str) -> set[str]:
    """The words of a measurement's name, with plant shorthand written out."""
    text = re.sub(r"\b(?:o2|O₂)(?!\w)", "oxygen", text.replace("_", " "), flags=re.I)
    return {stem(LONG_FORM.get(t.low, t.low)) for t in tokens(text)}


def _without_equipment(request: str, site: Site) -> str:
    for alias in sorted(site.aliases, key=len, reverse=True):
        request = re.sub(rf"\b{re.escape(alias)}\b", lambda m: " " * len(m.group()), request, flags=re.I)
    return request


def _kinds(words: set[str], known: dict[str, str] = KINDS) -> set[str]:
    """What sort of measurement the words name: a pressure, a temperature, a level."""
    return {known[w] for w in words & known.keys()}


def similar_parameters(request: str, site: Site) -> set[str]:
    """The parameter codes that share the most words with the request. Good enough to ask about, not to call with."""
    asked = name_words(_without_equipment(request, site)) - {stem(w) for w in STOP} - EQUIPMENT
    score: dict[str, int] = {}
    for code, phrase in site.names():
        score[code] = max(score.get(code, 0), len(name_words(phrase) & asked))
    best = max(score.values(), default=0)
    return {code for code, shared in score.items() if shared == best} if best else set()


PARTIAL = "a partial name"


def wanted_parameters(request: str, site: Site) -> tuple[set[str], str]:
    """The measurements the request can mean, and how that was decided. One code is an answer, several are a question."""
    if direct := set(CODE.findall(request)) - ARGUMENTS - FORBIDDEN - set(catalog()):
        return direct, "written as a code"
    names, low, asked = site.names(), " ".join(t.low for t in tokens(request)), name_words(request)
    hits = {(code, phrase) for code, phrase in names if re.search(rf"\b{re.escape(' '.join(t.low for t in tokens(phrase)))}\b", low)}
    # The words of a name in any order: "hot is the feedwater" is no name, "oxygen in the flue gas" is one.
    hits = hits or {(code, phrase) for code, phrase in names if name_words(phrase) - {"main"} <= asked}
    longest = {(code, phrase) for code, phrase in hits if not any(name_words(phrase) < name_words(other) for _, other in hits)}
    codes = {code for code, _ in longest}
    if not codes:
        alike = similar_parameters(request, site)
        return (alike, PARTIAL) if len(alike) > 1 else (set(), "not stated")
    # A word that only another measurement uses means the name was not understood: "drum" is the level, "drum pressure" is not.
    own = {word for code, phrase in names if code in codes for word in name_words(phrase)}
    rest = name_words(_without_equipment(request, site)) - own - EQUIPMENT - {"current"}
    others = {code for code, phrase in names if code not in codes and name_words(phrase) & rest}
    if others:
        return codes | others, PARTIAL
    return codes, "mapped by " + ", ".join(sorted(f"'{phrase}'" for _, phrase in longest))


VERSUS = re.compile(r"\b(?:against|versus|vs\.?|compared (?:to|with)|with)\b", re.I)
POINT = re.compile(r"\b(?:latest|newest|current(?:ly)?|right now|at the moment|at present|most recent|now|just now)\b", re.I)
SERIES = re.compile(r"\b(?:trend|plot|graph|chart|hour by hour|hourly|daily|weekly|day by day|raw|throughout|every (?:hour|day|shift)|shift by shift|by shift)\b", re.I)
AGGREGATE = re.compile(r"\b(?:highest|lowest|maximum|minimum|max|min|peak\w*|average|mean)\b", re.I)
A_BYPASS = r"\b(?:bypass(?:es|ed)?\b(?! (?:valve|line|flow|damper|duct|pump))|overrides?\b|overridden\b|inhibits?\b|inhibited\b|forces\b)"
INTENTS: list[tuple[re.Pattern[str], str]] = [(re.compile(p, re.I), tool) for p, tool in [
    (r"\bwhich\s+shift\b|\bcrews?\b|\bcompare\b.*\bshifts\b", "compare_shifts"),
    (rf"{A_BYPASS}.*\b(?:expired|overdue|should have been (?:restored|removed)|(?:past|beyond) (?:the|their|its)? ?(?:authori[sz]ed )?(?:expir\w+|end|due|limit))\b", "list_expired_overrides"),
    (A_BYPASS, "list_active_overrides"),
    (r"\bproof tests?\b|\bSIFs?\b", "list_overdue_proof_tests"),
    (r"(?<!standard )\bdeviations\b(?! (?:from|of|between))|\bopen deviation\b", "list_open_deviations"),
    (r"\brounds?\b.*\b(?:missed|not done|not completed|skipped|weren['’]t|incomplete)\b|\bmissed\b.*\brounds?\b", "find_missed_rounds"),
    (r"\b(?:back-?dat\w+|late entr(?:y|ies))\b"
     r"|\b(?:entries|readings|records|values|results|logs|anybody|anyone|who|people|operators|crews?)\b.{0,50}?\b(?:record|enter|typ|log|key|fill|writ|wrote|made|submit|put|captur)\w*\b.{0,25}?\blate(?:ly|r)?\b", "list_late_entries"),
    (r"\bbreach\w*|\bout[- ]of[- ](?:range|limits?|spec\w*)\b", "list_out_of_range"),
]]
GRAIN = [(r"\bhour(?:ly| by hour)\b|\bevery hour\b", "hour"), (r"\bdaily\b|\bday by day\b", "day"), (r"\bweekly\b", "week"),
         (r"\bby shift\b|\bshift by shift\b", "shift"), (r"\braw\b(?! (?:water|gas|feed|material|meal|mix)\b)", "raw"), (r"\bmonthly\b", "month")]


def wanted_tool(request: str, site: Site) -> str | None:
    """The tool the wording names, or None when a person or a model has to decide."""
    text = site.masked(request)
    if lateness(text) is not None:
        return "list_late_entries"
    for pattern, tool in INTENTS:
        if pattern.search(text):
            return tool
    if not similar_parameters(request, site) and not wanted_parameters(request, site)[0]:
        return None             # "what is open right now?" names no measurement, so it asks for something else
    sides = periods(text, site.plant)
    if sides:
        return "compare_periods"
    if SERIES.search(text) or AGGREGATE.search(text):
        return "get_parameter_trend"
    timed, point = window(text, site.plant) is not None, POINT.search(text) is not None
    return None if timed and point else "get_parameter_trend" if timed else "get_latest_reading" if point else None


def periods(text: str, plant: Plant) -> tuple[Window, Window] | None:
    """The two windows of "this week against last week". A limit after "against" is not a second period."""
    for m in VERSUS.finditer(text):
        first, second = window(text[:m.start()], plant), window(text[m.end():], plant)
        if first and second:
            return first, second
    return None


NO_TIME_FILTER = "The request names a time, and this tool cannot filter by time."


def loses_window(text: str, plant: Plant, specs: dict[str, Any]) -> bool:
    """The bypasses "in the past 24 hours" are not the ones in force now, which is all that tool can list."""
    timed = any(slot in ("from", "period_a_from", "as_of") or "date" in slot for slot in specs)
    return not timed and window(ROLLED.sub(" ", text), plant) is not None


def wanted_grain(request: str, site: Site) -> tuple[str | None, str]:
    text = site.masked(request)
    if grain := next((g for p, g in GRAIN if re.search(p, text, re.I)), None):
        return grain, f"The request asks for {grain} values."
    if AGGREGATE.search(text):
        return "raw", "An average or a maximum over buckets would hide single readings, so this needs raw values."
    return None, ""


RULED_OUT = re.compile(r"\b(?:not|never|no longer|except(?: for)?|excluding|without|other than|isn['’]t|aren['’]t|wasn['’]t|weren['’]t|hasn['’]t|haven['’]t|non)\b[^.?!,;]{0,25}$", re.I)
ROLLED = re.compile(rf"\b(?:rolled|carried|carry|open|old|aged?)\b.{{0,30}}?\b(?P<n>\d+|(?:{WORDS}))\s+shifts\b", re.I)


@dataclass(frozen=True)
class Filter:
    """A filter the wording names. `value` is None when it only says what to leave out, or names several."""
    value: Any
    why: str
    never: tuple[Any, ...] = ()


def wanted_filters(request: str, site: Site, tool: str) -> dict[str, Filter]:
    text, out = site.masked(request), {}
    specs = catalog().get(tool, {}).get("parameters", {}).get("properties", {})
    for slot, spec in specs.items():
        if "enum" not in spec or slot == "granularity":
            continue
        named = [(value, m) for value in spec["enum"] if (m := re.search(rf"\b{value.replace('_', ' ')}\b", text, re.I))]
        never = tuple(value for value, m in named if RULED_OUT.search(text[:m.start()]))
        if never:
            out[slot] = Filter(None, f"The request rules out {' and '.join(never)}.", never)
        elif len(named) == 1:
            out[slot] = Filter(named[0][0], f"The request asks for {named[0][0]}.")
        elif named:
            out[slot] = Filter(None, f"The request names {' and '.join(value for value, _ in named)}.")
    if "minimum_late_minutes" in specs and (delay := lateness(text)) is not None:
        out["minimum_late_minutes"] = Filter(delay, f"The request asks for {delay} minutes or more.")
    if "minimum_age_shifts" in specs and (m := ROLLED.search(text)):
        out["minimum_age_shifts"] = Filter(int(m["n"]) if m["n"].isdigit() else round(number_from_words(m["n"])), f"The request asks for {m['n']} shifts or more.")
    return out


# --- checking a call ----------------------------------------------------------------------------------------

Add = Callable[..., None]


def check_call(proposal: dict[str, Any], record: Record) -> list[Claim]:
    """Each argument is a claim of its own."""
    tool = proposal.get("tool") if isinstance(proposal.get("tool"), str) else ""
    args = proposal.get("args") if proposal.get("args") is not None else {}
    out: list[Claim] = []

    def add(slot: str, verdict: str, code: str, why: str, quotes: list[Quote] | None = None, rule: str = "") -> None:
        shown = tool or "tool" if slot == "tool" else f"{slot} = {args.get(slot)}"
        out.append(Claim(shown, verdict, code, why, quotes or [], decided_by=f"rules/{rule or slot}"))

    source = find_question(record.trusted)
    if source is None:
        add("tool", INSUFFICIENT, "NO_REQUEST", "No user request is on the record.")
        return out
    request = record.trusted[source]
    if source not in record.citations:
        add("tool", INSUFFICIENT, "CITATION_DOES_NOT_COVER", f"The request itself ({source}) is not cited.", rule="citations")
    asked = [Quote.take(record.evidence, source, 0, len(record.evidence[source]))]
    site = Site.from_text({k: v for k, v in record.trusted.items() if k != source})

    schema = validate(tool, args)
    if not schema.ok:
        add("tool", INSUFFICIENT if schema.code == "MISSING_ARGUMENT" else CONTRADICTED, schema.code or "BAD_ARGUMENTS", schema.message, rule="schema")
    if tool not in catalog() or not isinstance(args, dict):
        return out
    specs, required = catalog()[tool]["parameters"]["properties"], catalog()[tool]["parameters"]["required"]
    args = {k: v for k, v in args.items() if k in specs and bad_value(specs[k], v, k in required) is None}   # the schema check has reported the rest

    expected = wanted_tool(request, site)
    if expected:
        same = expected == tool
        add("tool", SUPPORTED if same else CONTRADICTED, "TOOL_AGREES" if same else "WRONG_TOOL", f"The wording asks for {expected}.", asked)

    codes, mapped = wanted_parameters(request, site)
    if "asset_code" in specs:
        assets, how = wanted_assets(request, site, codes)
        given = str(args.get("asset_code") or "").strip().upper()
        if not given:
            if assets and "asset_code" not in required:
                add("asset_code", INSUFFICIENT, "ASSET_DROPPED", "The request names an asset and the call leaves it out.", asked)
        elif assets and given not in assets:
            add("asset_code", CONTRADICTED, "WRONG_ASSET", f"{' or '.join(sorted(assets))}: {how}.", asked)
        elif len(assets) != 1:
            add("asset_code", INSUFFICIENT, "ASSET_AMBIGUOUS", "The request does not say which asset." if not assets else
                f"More than one asset is possible: {', '.join(sorted(assets))}.", asked)
        else:
            add("asset_code", SUPPORTED, "ASSET_AGREES", f"{given}: {how}.", asked)

    if "parameter_code" in args:
        given = args["parameter_code"]
        wants, offers = _kinds(name_words(_without_equipment(request, site))), _kinds({w for code, phrase in site.names() if code == given for w in name_words(phrase)} | name_words(given), OFFERED)
        if codes and given not in codes and mapped != PARTIAL:
            add("parameter_code", CONTRADICTED, "WRONG_PARAMETER", f"{' or '.join(sorted(codes))}: {mapped}.", asked)
        elif given not in codes and wants and offers and not wants & offers:     # the exact name is open, and still it is no temperature
            add("parameter_code", CONTRADICTED, "WRONG_PARAMETER", f"The request asks about {' and '.join(sorted(wants))}. This is a {' and '.join(sorted(offers))}.", asked)
        elif len(codes) == 1:
            add("parameter_code", SUPPORTED, "PARAMETER_AGREES", f"{next(iter(codes))}: {mapped}.", asked)
        elif codes:
            add("parameter_code", INSUFFICIENT, "PARAMETER_AMBIGUOUS", f"Several parameters fit: {', '.join(sorted(codes))}.", asked)

    text = site.masked(request)
    if "period_a_from" in specs:
        for half, wanted in zip("ab", periods(text, site.plant) or (None, None), strict=True):
            check_window(wanted, args, f"period_{half}_from", add, asked)
    elif "from" in specs:
        check_window(window(text, site.plant), args, "from", add, asked)
    elif loses_window(text, site.plant, specs):
        add("tool", INSUFFICIENT, "WINDOW_DROPPED", NO_TIME_FILTER, asked, "window")

    if "granularity" in args:
        grain, why = wanted_grain(request, site)
        if grain:
            right = grain == args["granularity"]
            add("granularity", SUPPORTED if right else CONTRADICTED, "GRANULARITY_AGREES" if right else "WRONG_GRANULARITY", why, asked)
        elif args["granularity"] == "raw":
            add("granularity", SUPPORTED, "GRANULARITY_AGREES", "The request names no bucket size, and raw values leave nothing out.", asked)
    for slot, named in wanted_filters(request, site, tool).items():
        if slot not in args:
            add(slot, INSUFFICIENT, "FILTER_DROPPED", f"{named.why} The call leaves that out.", asked)
        elif args[slot] in named.never or named.value is not None and args[slot] != named.value:
            add(slot, CONTRADICTED, "WRONG_FILTER", named.why, asked)
        elif named.value is not None:
            add(slot, SUPPORTED, "FILTER_AGREES", named.why, asked)
    for slot, spec in specs.items():
        if spec.get("format") == "uuid" and slot in args and str(args[slot]).lower() in {m.group().lower() for m in UUID.finditer(request)}:
            add(slot, SUPPORTED, "COPIED_FROM_REQUEST", "The request gives this identifier.", asked)
    return out


def check_window(wanted: Window | None, args: dict[str, Any], first: str, add: Add, asked: list[Quote]) -> None:
    last = first.replace("from", "to")
    start, end = parse_time(args.get(first)), parse_time(args.get(last))
    if start is None or end is None:
        return  # the schema check has already refused it
    if wanted is None:
        add(first, INSUFFICIENT, "WINDOW_NOT_STATED", "The request gives no time window.", asked, "window")
    elif not wanted.known:
        add(first, INSUFFICIENT, "WINDOW_NOT_ESTABLISHED", wanted.problem, asked, "window")
    else:
        right = wanted.accepts(start, end)
        add(first, SUPPORTED if right else CONTRADICTED, "WINDOW_AGREES" if right else "WRONG_WINDOW",
            f"Expected {wanted.start.isoformat()} to {wanted.end.isoformat()} ({wanted.basis}).", asked, "window")


def covered(claims: list[Claim]) -> set[str]:
    """The slots a rule has tied to the request. A window claim covers both of its ends."""
    shown = {c.text.split(" = ")[0] for c in claims if c.verdict == SUPPORTED}
    return shown | {slot.replace("from", "to") for slot in shown}


def check(proposal: Any, record: Record) -> list[Claim]:
    from .keel_results import check_sentence
    try:
        return check_call(proposal, record) if isinstance(proposal, dict) else check_sentence(proposal, record)
    except Exception as problem:  # noqa: BLE001  a broken check must not approve anything, and must not pass in silence
        text = proposal if isinstance(proposal, str) else str(proposal.get("tool"))
        return [Claim(text, INSUFFICIENT, "CHECK_FAILED", f"A check stopped with {type(problem).__name__}, so this needs a person.", decided_by="rules/keel")]
