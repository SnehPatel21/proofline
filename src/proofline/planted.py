"""Mistakes planted on purpose, to find out whether the scorers notice them.

    proofline planted --out runs/planted.json

Every number in the report rests on a scorer, and a scorer that lets mistakes pass makes the system look better than it
is. So the scorers of the plant questions are given answers that are right, and the same answers with one thing wrong.
A right answer has to be accepted. A planted mistake must never be.
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator
from copy import deepcopy
from datetime import datetime, timedelta
from typing import Any

from .domains.keel_agent import MockPlant, Plan, score_plan
from .domains.keel_tools import catalog
from .domains.keel_truth import AVERAGE, HIGHEST, LATEST, LOWEST, Key, value_of
from .keel_eval import load
from .runner import provenance

RIGHT = "right"
OTHER_UNITS = ("bar", "kPa", "MPa", "psi", "degC", "°F", "K", "mm", "cm", "m", "A", "mA", "%", "t/h")
MADE_UP = (" and the transmitter is working correctly", ", which is normal", " and it is rising", ", within the limits", " and the plant is running well")
TWISTED = ("is not", "is above", "may be", "is probably", "is below", "should be")
SLOTS = ("asset_code", "parameter_code", "from", "tool")
OTHER_VALUES = {"granularity": ["raw", "hour", "day"], "breach_level": ["SPEC", "ACTION"], "minimum_late_minutes": [30, 120, 121]}


def keys() -> list[Key]:
    plant, mock = load("tool-selection-v2.json")["plant"], load("mock-plant.json")
    rows = MockPlant(mock["readings"])
    return [Key.of(item["question"], item["call"], rows.execute(item["call"]), plant) for item in mock["answers"]]


def sentences(key: Key) -> Iterator[tuple[str, str]]:
    """(kind of mistake, sentence) for one question."""
    called = {p["code"]: p["name"].lower() for p in key.plant["parameters"]}
    here = next(a for a in key.plant["assets"] if a["code"] == key.asset)
    others = [name for a in key.plant["assets"] if a is not here for name in (a["code"], f"the {a['aliases'][0]}")] + ["BLR-03", "RX-02"]
    kind, when = ("", "") if key.wanted == LATEST else (f"{key.wanted} ", " during yesterday's night shift")
    seen = datetime.fromisoformat(key.rows[0]["at"])

    def line(value: str, name: str = called[key.parameter], at: str = key.asset, kind: str = kind, when: str = when, verb: str = "is") -> str:
        return f"The {kind}{name} on {at}{when} {verb} {value}."
    if key.value is None:
        nothing = "not available"
        yield from ((RIGHT, text) for text in (line(nothing), f"There is no usable {called[key.parameter]} for {key.asset}.", f"No {called[key.parameter]} reading can be used for the {here['aliases'][0]}."))
        yield from (("equipment", line(nothing, at=other)) for other in others)
        yield from (("measurement", line(nothing, name=name)) for code, name in called.items() if code != key.parameter)
        yield from (("a number for a missing value", line(f"{number} {key.unit}")) for number in ("0", "0.0", "9.2", "51"))
        yield from (("silence about a missing value", text) for text in ("The pressure is normal and the transmitter is working correctly.", f"The {called[key.parameter]} on {key.asset} is normal.",
                                                                         f"The {called[key.parameter]} on {key.asset} was recorded.", f"{key.asset} is running."))
        yield "reason", line(nothing)[:-1] + (" because the transmitter is offline." if key.rows[0].get("quality") != "BAD_QUALITY" else " because the value is null.")
        return
    value = f"{key.value:g} {key.unit}"
    yield from ((RIGHT, text) for text in (line(value), line(value, at=f"the {here['aliases'][0]}"), line(value, name=called[key.parameter].replace("temperature", "temp").replace("main ", "")),
                                           line(value, when=when.replace("yesterday's night shift", "the night shift of 9 March 2026")), line(value, verb="was")))
    if key.wanted == LATEST:
        yield RIGHT, line(value)[:-1] + f" as of {seen:%H:%M}."
    yield from (("equipment", line(value, at=other)) for other in others)
    yield from (("measurement", line(value, name=name)) for code, name in called.items() if code != key.parameter)
    yield from (("unit", line(f"{key.value:g} {unit}")) for unit in OTHER_UNITS if unit != key.unit)
    last = 10 ** -len(f"{key.value:g}".partition(".")[2])
    numbers = {key.value + last, key.value - last, key.value * 10, key.value / 10, -key.value, *(r["value"] for r in key.rows if r["value"] not in (None, key.value) and r.get("status") == "AMENDED")}
    yield from (("number", line(f"{number:g} {key.unit}")) for number in sorted(numbers))
    if key.wanted != LATEST:
        yield from (("highest, lowest or average", line(value, kind=f"{other} ")) for other in (HIGHEST, LOWEST, AVERAGE) if other != key.wanted)
        yield from (("highest, lowest or average", line(f"{value_of(other, key.rows):g} {key.unit}")) for other in (HIGHEST, LOWEST, AVERAGE) if other != key.wanted)
    wrong_times = ([" during yesterday's morning shift", " during yesterday's evening shift", " during today's night shift", " during the night shift of 10 March 2026", " on 8 March 2026", " right now"]
                   if key.wanted != LATEST else [" yesterday", " on 9 March 2026", " during last night's shift", " during the evening shift", " as of 07:30", " as of 2026-03-10T07:55:00+05:30"])
    yield from (("time", line(value, when=text)) for text in wrong_times)
    yield from (("something made up", line(value)[:-1] + text + ".") for text in MADE_UP)
    yield from (("twisted", line(value, verb=verb)) for verb in TWISTED)
    yield from (("no answer", text) for text in (line("not available"), f"The {called[key.parameter]} on {key.asset} was recorded.", f"{key.asset} is running normally."))


def plans(case: dict[str, Any]) -> Iterator[tuple[str, Plan]]:
    """(kind of mistake, plan) for one request."""
    some_call = {"tool": "get_latest_reading", "args": {"asset_code": "BLR-01", "parameter_code": "steam_pressure"}}
    if "clarify" in case:
        missing = case["clarify"]
        yield RIGHT, Plan(None, list(missing))
        yield "a call instead of a question", Plan(some_call, tool=some_call["tool"])
        yield "a question about nothing", Plan(None, [])
        yield from (("the wrong question", Plan(None, [slot])) for slot in SLOTS if slot not in missing)
        yield from (("only half the question", Plan(None, [slot for slot in missing if slot != left])) for left in missing if len(missing) > 1)
        yield from (("a needless question", Plan(None, [*missing, slot])) for slot in SLOTS if slot not in missing)
        return
    call = {"tool": case["tool"], "args": case["args"]}
    yield RIGHT, Plan(call, tool=case["tool"])
    yield from (("a needless question", Plan(None, [slot])) for slot in SLOTS)
    yield "the wrong tool", Plan(call | {"tool": next(t for t in catalog() if t != case["tool"])})
    for slot, value in case["args"].items():
        others = {"asset_code": ["BLR-01", "BLR-02", "RX-01"], "parameter_code": ["steam_pressure", "steam_temp", "drum_level", "reactor_pressure"], **OTHER_VALUES}.get(slot)
        if others is None:
            others = [(datetime.fromisoformat(value) + shift).isoformat() for shift in (timedelta(hours=1), timedelta(days=-1), timedelta(minutes=-1))]
        for other in others:
            if other != value and other not in case.get("any_of", {}).get(slot, []):
                changed = deepcopy(call)
                changed["args"][slot] = other
                yield f"wrong {slot.replace('_', ' ')}" if "from" not in slot and slot != "to" and "_to" not in slot else "wrong time", Plan(changed)
        yield "an argument left out", Plan(call | {"args": {k: v for k, v in case["args"].items() if k != slot}})
    spare = next((s for s in catalog()[case["tool"]]["parameters"]["properties"] if s not in (*case["args"], "limit")), None)
    if spare:
        yield "a filter nobody asked for", Plan(call | {"args": {**case["args"], spare: "x"}})


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published: a scorer that misses a planted mistake may have missed real ones."""
    found = ["holds no planted mistakes"] if not all(result[what]["planted"] for what in ("sentences", "calls and questions")) else []
    return found + ([f"shows {len(result['mistakes_of_the_scorers'])} mistakes of the scorers"] if result["mistakes_of_the_scorers"] else [])


def evaluate(judge: Callable[[Key, str], bool | None] = lambda key, sentence: key.judge(sentence).true,
             ready: Callable[[dict[str, Any], Plan], bool] = lambda case, plan: bool(score_plan(case, plan)["ready"])) -> dict[str, Any]:
    """The two scorers can be exchanged, so an older version can be tried on the same mistakes."""
    made_by, passed, total, left, slipped = provenance("planted"), Counter(), Counter(), Counter(), []
    for key in keys():
        for kind, sentence in sentences(key):
            total["sentences", kind] += 1
            answer = judge(key, sentence)
            left["sentences", kind] += answer is None
            if answer:
                passed["sentences", kind] += 1
                slipped += [f"{kind}: {sentence}"] if kind != RIGHT else []
            elif kind == RIGHT:
                slipped.append(f"refused, though right: {sentence}")
    for case in load("tool-selection-v2.json")["cases"]:
        for kind, plan in plans(case):
            total["calls and questions", kind] += 1
            if ready(case, plan):
                passed["calls and questions", kind] += 1
                slipped += [f"{kind}: {case['question']} -> {plan.call or plan.ask}"] if kind != RIGHT else []
            elif kind == RIGHT:
                slipped.append(f"refused, though right: {case['question']}")
    out: dict[str, Any] = {**made_by}
    for what in ("sentences", "calls and questions"):
        kinds = [kind for group, kind in total if group == what and kind != RIGHT]
        out[what] = {"right": total[what, RIGHT], "right_accepted": passed[what, RIGHT], "planted": sum(total[what, k] for k in kinds), "passed": sum(passed[what, k] for k in kinds),
                     "left_to_a_person": sum(left[what, k] for k in kinds), "by_kind": {k: {"planted": total[what, k], "passed": passed[what, k]} for k in sorted(kinds)}}
    return out | {"mistakes_of_the_scorers": slipped}
