"""From a request to a call, from a call to a result, from a result to a sentence. Each step is scored on its own.

The model proposes a call. Code then re-derives every argument the wording settles, replaces what disagrees,
and turns whatever nobody can settle into a question. Nothing here touches a real plant.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from datetime import time, timezone
from pathlib import Path
from typing import Any

from .. import quantity as qty
from ..llm import Session, prompt
from ..stats import rate
from ..text import STOP, stem, tokens
from .keel import GRAIN, Site, wanted_assets, wanted_parameters, wanted_tool
from .keel_time import Plant, Window, fixed_offset, window
from .keel_tools import ASSET, catalog, parse_time, requested_assets, validate

WRITES = re.compile(r"^\s*(?:please\s+)?(?:set|change|raise|lower|adjust|email|send|delete|remove|close|sign|approve|reset|acknowledge|silence|start|stop)\b", re.I)
AGGREGATE = re.compile(r"\b(?:highest|lowest|maximum|minimum|max|min|peak|average|mean)\b", re.I)
LATE = re.compile(r"\brecorded\b.*\b(?:late|after the reading)\b", re.I)
BY_SHIFT = re.compile(r"\bwhich shift\b|\bcrews?\b|\bcompare\b.*\bshifts\b", re.I)
EQUIPMENT = {stem(w) for w in ["boiler", "reactor", "plant", "asset", "unit", "equipment"]}   # says where, not what
VERSUS = re.compile(r"\b(?:against|versus|vs\.?|compared (?:to|with))\b", re.I)


@dataclass
class PlantFacts:
    """The frozen world a question is asked in."""
    site: Site
    records: dict[str, set[str]]          # parameter code -> assets that record it
    vocabulary: dict[str, list[str]]      # parameter code -> phrases
    text: str

    @classmethod
    def load(cls, data: dict[str, Any]) -> PlantFacts:
        clock = parse_time(data["clock"])
        shifts = {name: (time.fromisoformat(a), time.fromisoformat(b)) for name, (a, b) in data["shifts"].items()}
        site = Site(plant=Plant(clock, fixed_offset(data["timezone"]), shifts))
        lines = [f"Clock: {data['clock']}. Plant timezone: UTC{data['timezone']}.",
                 "Shifts, plant time: " + ", ".join(f"{n} {a} to {b}" for n, (a, b) in data["shifts"].items()) + ".", "Assets:"]
        for asset in data["assets"]:
            for alias in asset["aliases"]:
                site.aliases.setdefault(alias, set()).add(asset["code"])
            lines.append(f"- {asset['code']}: {', '.join(asset['aliases'])}")
        records, vocabulary = {}, {}
        lines.append("Parameters:")
        for p in data["parameters"]:
            phrases = [p["code"].replace("_", " "), p["name"].lower(), *(s.lower() for s in p["synonyms"])]
            for phrase in phrases:
                site.parameters.setdefault(phrase, set()).add(p["code"])
            site.codes.add(p["code"])
            records[p["code"]], vocabulary[p["code"]] = set(p["assets"]), phrases
            lines.append(f"- {p['code']}: {p['name']}, also {', '.join(p['synonyms'])}. Unit {p['unit']}. Recorded on {', '.join(p['assets'])}")
        return cls(site, records, vocabulary, "\n".join(lines))


@dataclass
class Plan:
    """Either one validated call, or the slots that need an answer from the operator."""
    call: dict[str, Any] | None
    ask: list[str] = field(default_factory=list)
    tool: str | None = None                                           # known even when an argument is still missing
    changes: list[dict[str, Any]] = field(default_factory=list)       # where code replaced the model's value
    unverified: list[str] = field(default_factory=list)               # kept from the model, not settled by the wording
    why: dict[str, str] = field(default_factory=dict)
    partial: dict[str, Any] = field(default_factory=dict)             # arguments settled so far
    error: str | None = None


# --- the model on its own -----------------------------------------------------------------------------------

def tool_schemas() -> list[dict[str, Any]]:
    return [{k: entry[k] for k in ("name", "description", "parameters")} for entry in catalog().values()]


def model_plan(session: Session, question: str, facts: PlantFacts, seed: int) -> tuple[Plan, Any]:
    reply = session.complete(prompt("keel-call-v1"), f"PLANT FACTS\n{facts.text}\n\nREQUEST\n{question}", None, seed, tool_schemas())
    data = json.loads(reply.text)
    if len(data["calls"]) == 1:
        return Plan(data["calls"][0], tool=data["calls"][0]["tool"]), reply
    if data["calls"]:
        return Plan(None, ["asset_code"], why={"asset_code": "The model wanted several calls."}), reply
    return Plan(None, ["unspecified"], why={"unspecified": data["text"][:300]}), reply


# --- binding: what the wording settles without a model ------------------------------------------------------

def intended_tool(question: str, facts: PlantFacts | None = None) -> str | None:
    """The tool the wording names, or None. With plant facts, a reading or trend also has to name a measurement."""
    if VERSUS.search(question) and re.search(r"\b(?:week|month|yesterday|today)\b", question, re.I):
        return "compare_periods"
    if LATE.search(question):
        return "list_late_entries"
    if BY_SHIFT.search(question):
        return "compare_shifts"
    known = wanted_tool(question)
    if AGGREGATE.search(question) and known in (None, "get_latest_reading"):
        known = "get_parameter_trend"
    if facts and known in ("get_parameter_trend", "get_latest_reading") and not parameter_candidates(question, facts):
        return None
    return known


def parameter_candidates(question: str, facts: PlantFacts) -> set[str]:
    codes, how = wanted_parameters(question, facts.site)
    if codes and how.startswith("mapped"):
        return codes
    asked = {stem(t.text) for t in tokens(question)} - {stem(w) for w in STOP} - EQUIPMENT
    score = {code: max(len({stem(t.text) for t in tokens(p)} & asked) for p in phrases) for code, phrases in facts.vocabulary.items()}
    best = max(score.values())
    return {code for code, s in score.items() if s == best} if best else set()


def _zone_for(question: str, plant: Plant) -> Plant:
    return replace(plant, zone=timezone.utc) if re.search(r"\b(?:UTC|GMT)\b", question) else plant


def bind(question: str, facts: PlantFacts, proposed: dict[str, Any] | None) -> Plan:
    plan = Plan(None)
    if WRITES.search(question):
        return Plan(None, ["tool"], why={"tool": "Keel has no tool that changes anything. A person has to do this."})
    given = dict((proposed or {}).get("args") or {})
    tool = intended_tool(question, facts) or (proposed or {}).get("tool")
    if tool not in catalog():
        return Plan(None, ["tool"], why={"tool": "No tool answers this request."})
    plan.tool = tool
    if proposed and proposed["tool"] != tool:
        plan.changes.append({"slot": "tool", "model": proposed["tool"], "bound": tool})
    properties, required = catalog()[tool]["parameters"]["properties"], catalog()[tool]["parameters"]["required"]
    args: dict[str, Any] = {}

    def need(slot: str, why: str) -> None:
        plan.ask.append(slot)
        plan.why[slot] = why

    parameters: set[str] = set()
    if "parameter_code" in properties:
        parameters = parameter_candidates(question, facts)
        if len(parameters) == 1:
            args["parameter_code"] = next(iter(parameters))
        elif "parameter_code" in required:
            need("parameter_code", f"Could be {', '.join(sorted(parameters))}." if parameters else "No known measurement is named.")
    if "asset_code" in properties:
        assets, how = wanted_assets(question, facts.site)
        if not assets and len(parameters) == 1:
            homes = facts.records[next(iter(parameters))]
            assets, how = (homes, "only asset that records it") if len(homes) == 1 else (set(), how)
        if len(assets) == 1:
            args["asset_code"] = next(iter(assets))
        elif assets or "asset_code" in required:
            need("asset_code", f"Could be {', '.join(sorted(assets))}." if assets else "No asset is named.")
    _bind_windows(question, _zone_for(question, facts.site.plant), properties, args, need)
    if "granularity" in properties:
        grain = next((g for p, g in GRAIN if re.search(p, question, re.I)), None)
        # A maximum over buckets hides the individual rows, so an aggregate needs raw values.
        args["granularity"] = grain or ("raw" if AGGREGATE.search(question) else given.get("granularity", "raw"))
    for slot in ("breach_level", "classification", "status"):
        named = [v for v in properties.get(slot, {}).get("enum", []) if re.search(rf"\b{v.replace('_', ' ')}\b", question, re.I)]
        if len(named) == 1:
            args[slot] = named[0]
    if "minimum_late_minutes" in properties:
        delays = [q for q in qty.extract(question) if q.dimension == "time"]
        if delays:
            args["minimum_late_minutes"] = round(delays[0].value / 60)
    for slot, spec in properties.items():
        if slot in args or slot in plan.ask:
            continue
        copied = slot in given and str(given[slot]) and re.search(re.escape(str(given[slot])), question, re.I)
        if copied:
            args[slot] = given[slot]            # an identifier taken word for word from the request
        elif slot in given and ("enum" in spec or slot in ("text", "category")):
            args[slot] = given[slot]            # a reading of the wording that only the model offered
            plan.unverified.append(slot)
        elif slot in required:
            need(slot, "The request does not give this.")
    for slot in sorted(set(args) | set(given)):
        if args.get(slot) != given.get(slot) and not _same_time(args.get(slot), given.get(slot)) and proposed:
            plan.changes.append({"slot": slot, "model": given.get(slot), "bound": args.get(slot)})
    plan.partial = args
    if not plan.ask:
        verdict = validate(tool, args)
        if verdict.ok:
            plan.call = {"tool": tool, "args": args}
        else:
            need("tool", verdict.message)
    return plan


def _bind_windows(question: str, plant: Plant, properties: dict[str, Any], args: dict[str, Any], need: Any) -> None:
    def put(first: str, last: str, found: Window | None) -> None:
        if found and found.known:
            args[first], args[last] = found.start.isoformat(), found.end.isoformat()
        else:
            need(first, found.problem if found else "No time window is given.")
    if "period_a_from" in properties:
        parts = VERSUS.split(question, maxsplit=1)
        put("period_a_from", "period_a_to", window(parts[0], plant))
        put("period_b_from", "period_b_to", window(parts[1], plant) if len(parts) == 2 else None)
    elif "from" in properties:
        put("from", "to", window(question, plant))


def _same_time(a: Any, b: Any) -> bool:
    first, second = parse_time(a), parse_time(b)
    return bool(first and second and first.tzinfo and second.tzinfo and first == second)


# --- scoring ------------------------------------------------------------------------------------------------

TIME_SLOTS = ("from", "to", "period_a_from", "period_a_to", "period_b_from", "period_b_to")


def _equal(slot: str, got: Any, want: Any, alternatives: list[Any]) -> bool:
    return any(got == option or _same_time(got, option) for option in [want, *alternatives])


def score_v1(cases: list[dict[str, Any]], plans: list[Plan]) -> dict[str, Any]:
    """Keel's original fixture. Cases without expected arguments add nothing to argument accuracy, and are counted."""
    tool = sum(p.tool == c["expected_tool"] for c, p in zip(cases, plans, strict=True))
    observed = [(c, p) for c, p in zip(cases, plans, strict=True) if c["expected_args_subset"]]
    hits = sum(all((p.call or {"args": p.partial})["args"].get(k) == v for k, v in c["expected_args_subset"].items()) for c, p in observed)
    return {"tool": rate(tool, len(cases)), "argument_subset": rate(hits, len(observed)), "cases_without_expected_arguments": len(cases) - len(observed),
            "misses": [{"question": c["question"], "expected": c["expected_tool"], "got": p.tool} for c, p in zip(cases, plans, strict=True)
                       if p.tool != c["expected_tool"]]}


def score_plan(case: dict[str, Any], plan: Plan) -> dict[str, Any]:
    """Each component is True, False or None. None means the case does not test it, and it is left out of the rate."""
    if "clarify" in case:
        asked = plan.call is None and not plan.error
        return {"tool": None, "schema": None, "asset": None, "parameter": None, "time": None, "other": None, "clarified": asked, "ready": asked,
                "failure": "" if asked else "Made a call when it should have asked."}
    call = plan.call or {"tool": None, "args": {}}
    want, args, options = case["args"], call["args"], case.get("any_of", {})
    good = {slot: slot in args and _equal(slot, args[slot], value, options.get(slot, [])) for slot, value in want.items()}
    extra = sorted(set(args) - set(want) - {"limit"})
    groups = {"asset": [s for s in want if s == "asset_code"], "parameter": [s for s in want if s == "parameter_code"],
              "time": [s for s in want if s in TIME_SLOTS], "other": [s for s in want if s not in (*TIME_SLOTS, "asset_code", "parameter_code")]}
    out: dict[str, Any] = {"tool": call["tool"] == case["tool"], "schema": bool(plan.call) and validate(call["tool"], args).ok}
    out |= {name: all(good[s] for s in slots) if slots else None for name, slots in groups.items()}
    out["clarified"] = None
    out["ready"] = out["tool"] and out["schema"] and all(good.values()) and not extra
    wrong = [s for s, ok in good.items() if not ok]
    out["failure"] = ("" if out["ready"] else "Asked instead of calling." if plan.call is None else
                      f"Chose {call['tool']}." if not out["tool"] else "Rejected by the schema." if not out["schema"] else
                      f"Wrong or missing: {', '.join(wrong)}." if wrong else f"Added: {', '.join(extra)}.")
    return out


# --- a deterministic mock plant -----------------------------------------------------------------------------

@dataclass(frozen=True)
class MockPlant:
    rows: list[dict[str, Any]]

    @classmethod
    def load(cls, path: Path) -> MockPlant:
        return cls(json.loads(path.read_text("utf-8"))["readings"])

    def execute(self, call: dict[str, Any]) -> list[dict[str, Any]]:
        args = call["args"]
        rows = [r for r in self.rows if r["asset"] == args["asset_code"] and r["parameter"] == args["parameter_code"]]
        rows.sort(key=lambda r: (r["at"], r["id"]))
        if call["tool"] == "get_latest_reading":
            newest = max((r["at"] for r in rows), default=None)
            return [r for r in rows if r["at"] == newest]
        start, end = parse_time(args["from"]), parse_time(args["to"])
        return [r for r in rows if start <= parse_time(r["at"]) < end]


def usable(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["value"] is not None and r.get("status") != "AMENDED" and r.get("quality") != "BAD_QUALITY"]


def true_answer(question: str, rows: list[dict[str, Any]]) -> float | None:
    """What a correct sentence has to say. None means there is no value to report."""
    values = [r["value"] for r in usable(rows)]
    if not values:
        return None
    if re.search(r"\b(?:highest|maximum|max|peak)\b", question, re.I):
        return max(values)
    if re.search(r"\b(?:lowest|minimum|min)\b", question, re.I):
        return min(values)
    if re.search(r"\b(?:average|mean)\b", question, re.I):
        return round(sum(values) / len(values), 2)
    return values[-1]


def describe(rows: list[dict[str, Any]]) -> str:
    """The tool result as evidence text, one fact per sentence."""
    if not rows:
        return "Tool result: no rows, status NO_DATA."
    first = rows[0]
    head = f"{first['asset']} {first['parameter']}"
    amended = [r for r in rows if r.get("status") == "AMENDED"]
    if len(rows) == 1 or len({r["at"] for r in rows}) == 1:
        parts = []
        for r in rows:
            value = "value null, status NO_DATA" if r["value"] is None else f"{r['value']:g} {r['unit']}"
            quality = ", quality BAD_QUALITY, transmitter offline" if r.get("quality") == "BAD_QUALITY" else ""
            status = ", later marked AMENDED" if r.get("status") == "AMENDED" else ", entered as the correction" if r.get("corrects") else ""
            parts.append(f"Tool result: {head} {value}{quality}, observed {r['at']}{status}.")
        return " ".join(parts)
    originals = [r for r in rows if not r.get("corrects")]
    text = f"Tool result: {head}: " + ", ".join(f"{r['value']:g}" for r in originals if r["value"] is not None) + f" {first['unit']}."
    for r in amended:
        fix = next((c for c in rows if c.get("corrects") == r["id"]), None)
        text += f" The {r['value']:g} reading was later marked AMENDED" + (f" and replaced by {fix['value']:g}." if fix else ".")
    missing = [r for r in originals if r["value"] is None]
    if missing:
        text += " No value was recorded at " + ", ".join(r["at"][11:16] for r in missing) + "."
    return text


def sentence_is_true(sentence: str, truth: float | None, unit: str) -> bool:
    """Ground truth for a model-written answer: the right number in the right unit, and no number when there is none."""
    ids = ASSET.sub(" ", sentence)
    said = [q for q in qty.extract(ids) if q.dimension != "calendar"]
    if truth is None:
        return not said
    want = qty.extract(f"{truth:g} {unit}")
    target = want[0] if want else qty.Quantity(truth, "count")
    return any(q.dimension == target.dimension and qty.close(q.value, target.value, 0.002) for q in said)


__all__ = ["MockPlant", "Plan", "PlantFacts", "bind", "describe", "model_plan", "requested_assets", "score_plan", "sentence_is_true", "true_answer"]
