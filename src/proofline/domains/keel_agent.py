"""From a request to a call, from a call to a result, from a result to a sentence. Each step is scored on its own.

The model proposes a call. Code then re-derives every argument the wording settles, replaces what disagrees,
and turns whatever nobody can settle into a question. Nothing here touches a real plant.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..llm import Session, prompt
from ..stats import rate
from .keel import (
    NO_TIME_FILTER,
    UUID,
    Site,
    loses_window,
    periods,
    similar_parameters,
    wanted_assets,
    wanted_filters,
    wanted_grain,
    wanted_parameters,
    wanted_tool,
)
from .keel_time import Plant, Window, fixed_offset, minutes, window
from .keel_tools import catalog, parse_time, validate
from .keel_truth import UNREAD, asked_for

CHANGES = r"(?:set(?!\s*-?\s*points?\b)|change|raise|lower|adjust|increase|reduce|email|send|delete|remove|close|sign|approve|reject|reset|acknowledge|silence|start|stop|shut)"
WRITES = re.compile(rf"^\W*(?:please\s+|(?:can|could|would|will) you\s+(?:please\s+)?)?{CHANGES}\b", re.I)
READS = re.compile(r"^\W*(?:lower|close|start|stop|set|sign)\b[^.!]*\?\s*$", re.I)      # "Lower drum level on BLR-04 right now?"
ALSO_WRITES = re.compile(r"\b(?:and|then)\s+(?:then\s+|also\s+)?(?:set(?!\s*-?\s*points?\b)|change|email|send|delete|approve|reject|reset|acknowledge|silence)\b", re.I)
AT_MOST = re.compile(r"\b(?:top|first|limit(?: of)?)\s+(\d{1,4})\b(?!\s*(?:hours?|days?|minutes?|shifts?|weeks?|months?|:))|\b(\d{1,4})\s+(?:rows|results|lines)\b", re.I)


@dataclass
class PlantFacts:
    """The frozen world a question is asked in."""
    site: Site
    text: str

    @classmethod
    def load(cls, data: dict[str, Any]) -> PlantFacts:
        shifts = {name: (minutes(a), minutes(b)) for name, (a, b) in data["shifts"].items()}
        site = Site(plant=Plant(parse_time(data["clock"]), fixed_offset(data["timezone"]), shifts))
        lines = [f"Clock: {data['clock']}. Plant timezone: UTC{data['timezone']}.",
                 "Shifts, plant time: " + ", ".join(f"{n} {a} to {b}" for n, (a, b) in data["shifts"].items()) + ".", "Assets:"]
        for asset in data["assets"]:
            for alias in asset["aliases"]:
                site.aliases.setdefault(alias.lower(), set()).add(asset["code"])
            lines.append(f"- {asset['code']}: {', '.join(asset['aliases'])}")
        lines.append("Parameters:")
        for p in data["parameters"]:
            for phrase in (p["code"].replace("_", " "), p["name"], *p["synonyms"]):
                site.parameters.setdefault(phrase.lower(), set()).add(p["code"])
            site.codes.add(p["code"])
            if len(p["assets"]) == 1:
                site.only.setdefault(p["assets"][0], set()).add(p["code"])
            lines.append(f"- {p['code']}: {p['name']}, also {', '.join(p['synonyms'])}. Unit {p['unit']}. Recorded on {', '.join(p['assets'])}")
        return cls(site, "\n".join(lines))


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
    # One request is one call here. Several calls are read as the question which of them is meant, so they raise the arguments in which they differ.
    slots = sorted({slot for call in data["calls"] for slot in call["args"]})
    differ = [slot for slot in slots if len({json.dumps(call["args"].get(slot)) for call in data["calls"]}) > 1]
    if data["calls"]:
        return Plan(None, differ or ["tool"], why=dict.fromkeys(differ or ["tool"], f"The model wanted {len(data['calls'])} calls.")), reply
    return Plan(None, slots := asked_for(data["text"]), why=dict.fromkeys(slots, data["text"][:300])), reply


# --- binding: what the wording settles without a model ------------------------------------------------------

def bind(question: str, facts: PlantFacts, proposed: dict[str, Any] | None) -> Plan:
    """Fill the call from the wording, using the same reading of a request that the checker uses."""
    if WRITES.search(question) and not READS.search(question) or ALSO_WRITES.search(question):
        return Plan(None, ["tool"], why={"tool": "Keel has no tool that changes or sends anything. A person has to do this."})
    site, text = facts.site, facts.site.masked(question)
    given = dict((proposed or {}).get("args") or {})
    settled = wanted_tool(question, site)
    tool = settled or (proposed or {}).get("tool")
    if tool not in catalog():
        return Plan(None, ["tool"], why={"tool": "No tool answers this request."})
    plan = Plan(None, tool=tool, unverified=[] if settled else ["tool"])
    if proposed and proposed["tool"] != tool:
        plan.changes.append({"slot": "tool", "model": proposed["tool"], "bound": tool})
    specs, required = catalog()[tool]["parameters"]["properties"], catalog()[tool]["parameters"]["required"]
    args = plan.partial

    def need(slot: str, why: str) -> None:
        plan.ask.append(slot)
        plan.why[slot] = why

    def put(first: str, found: Window | None) -> None:
        if found and found.known:
            args[first], args[first.replace("from", "to")] = found.start.isoformat(), found.end.isoformat()
        else:
            need(first, found.problem if found else "No time window is given.")

    parameters = wanted_parameters(question, site)[0]
    if "parameter_code" in specs:
        if len(parameters) == 1:
            args["parameter_code"] = next(iter(parameters))
        elif "parameter_code" in required:
            choices = sorted(parameters or similar_parameters(question, site))
            need("parameter_code", f"Could be {', '.join(choices)}." if choices else "No known measurement is named.")
    if "asset_code" in specs:
        assets = wanted_assets(question, site, parameters)[0]
        if len(assets) == 1:
            args["asset_code"] = next(iter(assets))
        elif assets or "asset_code" in required:
            need("asset_code", f"Could be {', '.join(sorted(assets))}." if assets else "No asset is named.")
    if "period_a_from" in specs:
        for half, found in zip("ab", periods(text, site.plant) or (None, None), strict=True):
            put(f"period_{half}_from", found)
    elif "from" in specs:
        put("from", window(text, site.plant))
    elif loses_window(text, site.plant, specs):
        need("tool", NO_TIME_FILTER)
    if "granularity" in specs and (grain := wanted_grain(question, site)[0]):
        args["granularity"] = grain
    for slot, named in wanted_filters(question, site, tool).items():
        if named.value is None:
            need(slot, f"{named.why} Keel filters for one value at a time.")
        else:
            args[slot] = named.value
    if "limit" in specs and (m := AT_MOST.search(text)):
        args["limit"] = int(m[1] or m[2])
    identifiers = {m.group().lower() for m in UUID.finditer(question)}
    for slot, spec in specs.items():
        if slot in args or slot in plan.ask or slot.replace("to", "from") in plan.ask:
            continue
        value = given.get(slot)
        if spec.get("format") == "uuid" and len(identifiers) == 1:
            args[slot] = next(iter(identifiers))
        elif spec["type"] == "string" and "enum" not in spec and _copied(value, question):
            args[slot] = value                                  # word for word from the request
        elif slot in ("granularity", "text") and slot in required:
            args[slot] = value or ("raw" if slot == "granularity" else text.strip())
            if value:
                plan.unverified.append(slot)                    # only the model offers this reading of the request
        elif slot in required:
            need(slot, "The request does not give this.")
        # An optional filter that nothing in the request names is dropped, because it would hide rows in silence.
    for slot in sorted(set(args) | set(given)):
        if proposed and args.get(slot) != given.get(slot) and not _same_time(args.get(slot), given.get(slot)):
            plan.changes.append({"slot": slot, "model": given.get(slot), "bound": args.get(slot)})
    if not plan.ask:
        verdict = validate(tool, args)
        if verdict.ok:
            plan.call = {"tool": tool, "args": dict(args)}
        else:
            need("tool", verdict.message)
    return plan


def _copied(value: Any, question: str) -> bool:
    return isinstance(value, str) and bool(value.strip()) and re.search(rf"(?<![\w-]){re.escape(value.strip())}(?![\w-])", question, re.I) is not None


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
    """Each component is True, False or None. None means the case does not test it, and it is left out of the rate.

    A question counts for what it asks. `clarified` needs every argument that is missing. `needless` lists what was asked
    although the request gives it, so that a system which asks about everything does not look careful."""
    missing, asked = set(case.get("clarify", [])), set(plan.ask) if plan.call is None else set()
    needless = sorted(asked - missing)
    if missing:
        clarified = plan.call is None and not plan.error and missing <= asked
        return {"tool": None, "schema": None, "asset": None, "parameter": None, "time": None, "other": None, "clarified": clarified, "needless": needless, "ready": clarified and not needless,
                "failure": "Made a call when it should have asked." if plan.call else "No answer." if plan.error else
                           f"Did not ask for: {', '.join(sorted(missing - asked))}." if missing - asked else f"Asked for what the request gives: {', '.join(needless)}." if needless else ""}
    call = plan.call or {"tool": None, "args": {}}
    want, args, options = case["args"], call["args"], case.get("any_of", {})
    good = {slot: slot in args and _equal(slot, args[slot], value, options.get(slot, [])) for slot, value in want.items()}
    extra = sorted(set(args) - set(want) - {"limit"})
    groups = {"asset": [s for s in want if s == "asset_code"], "parameter": [s for s in want if s == "parameter_code"],
              "time": [s for s in want if s in TIME_SLOTS], "other": [s for s in want if s not in (*TIME_SLOTS, "asset_code", "parameter_code")]}
    out: dict[str, Any] = {"tool": call["tool"] == case["tool"], "schema": bool(plan.call) and validate(call["tool"], args).ok}
    out |= {name: all(good[s] for s in slots) if slots else None for name, slots in groups.items()}
    out["clarified"], out["needless"] = None, needless
    out["ready"] = out["tool"] and out["schema"] and all(good.values()) and not extra
    wrong = [s for s, ok in good.items() if not ok]
    out["failure"] = ("" if out["ready"] else "No answer." if plan.error else "Asked instead of calling." if plan.call is None else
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
        rows.sort(key=lambda r: (parse_time(r["at"]), r["id"]))
        if call["tool"] == "get_latest_reading":
            newest = max((parse_time(r["at"]) for r in rows), default=None)
            return [r for r in rows if parse_time(r["at"]) == newest]
        start, end = parse_time(args["from"]), parse_time(args["to"])
        return [r for r in rows if start <= parse_time(r["at"]) < end]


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
    for r in originals:
        if r.get("quality") == "BAD_QUALITY" and r["value"] is not None:
            text += f" The {r['value']:g} reading at {r['at'][11:16]} is flagged BAD_QUALITY, transmitter offline."
    missing = [r for r in originals if r["value"] is None]
    if missing:
        text += " No value was recorded at " + ", ".join(r["at"][11:16] for r in missing) + "."
    return text


__all__ = ["UNREAD", "MockPlant", "Plan", "PlantFacts", "bind", "describe", "model_plan", "score_plan", "score_v1"]
