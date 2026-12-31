"""Scores the Keel adapter: which tool, which arguments, and whether the final sentence is true.

    proofline keel --trials 3 --out runs/keel.json
"""
from __future__ import annotations

import json
from typing import Any

from .domains.keel_agent import (
    UNREAD,
    MockPlant,
    Plan,
    PlantFacts,
    bind,
    describe,
    model_plan,
    score_plan,
    score_v1,
)
from .domains.keel_tools import KEEL_REVISION, validate
from .domains.keel_truth import Key
from .engine import verify
from .grounding import GroundingJudge
from .llm import ModelError, Models, prompt, prompt_id
from .model import SUPPORTED
from .runner import ROOT, provenance
from .stats import percentile, rate

COMPONENTS = ("tool", "schema", "asset", "parameter", "time", "other", "clarified", "ready")


def load(name: str) -> dict[str, Any]:
    return json.loads((ROOT / "evals/keel" / name).read_text("utf-8-sig"))


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """None marks a component the case does not test. It is left out, and `of` shows how many were counted."""
    out = {name: rate(sum(r["score"][name] is True for r in rows), sum(r["score"][name] is not None for r in rows)) for name in COMPONENTS}
    calls = [r for r in rows if r["score"]["tool"] is not None]
    out["ready_when_answerable"] = rate(sum(bool(r["score"]["ready"]) for r in calls), len(calls))
    out["wrong_calls_sent"] = rate(sum(r["call"] is not None and not r["score"]["ready"] for r in rows), len(rows))
    out["needless_questions"] = rate(sum(bool(r["score"]["needless"]) for r in rows), len(rows))
    return out


TRIALS = 3


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published."""
    ids, questions, found = [c["id"] for c in load("tool-selection-v2.json")["cases"]], len(load("mock-plant.json")["answers"]), []
    if result["trials"] != TRIALS:
        found.append(f"has {result['trials']} repeats and {TRIALS} are needed")
    for name in ("model", "bound"):
        if [r["id"] for r in result["rows"][name]] != ids or result["v2_all_trials"][name]["ready"]["of"] != len(ids) * result["trials"]:
            found.append(f"leaves out calls of the {name} system")
    if len(result["answers"]) != questions * result["trials"]:
        found.append("leaves out sentences")
    if result["unanswered"]:
        found.append(f"has {result['unanswered']} questions without an answer")
    if result["unread"]:
        found.append(f"holds {len(result['unread'])} texts that a person has to read first")
    return found


def evaluate(models: Models, trials: int = 1, progress: bool = True) -> dict[str, Any]:
    v2, v1, mock = load("tool-selection-v2.json"), load("tool-selection-v1.json"), load("mock-plant.json")
    facts, plant = PlantFacts.load(v2["plant"]), MockPlant(mock["readings"])
    systems: dict[str, list[dict[str, Any]]] = {"model": [], "bound": []}
    first: dict[str, list[dict[str, Any]]] = {"model": [], "bound": []}
    latency, old_scores, answers, unanswered = [], [], [], 0
    for trial in range(1, trials + 1):
        for case in v2["cases"]:
            alone, spent = _ask(models, case["question"], facts, trial)
            if spent is not None:
                latency.append(spent)
            unanswered += bool(alone.error)
            for name, plan in (("model", alone), ("bound", bind(case["question"], facts, alone.call))):
                row = {"id": case["id"], "group": case["group"], "change": case["change"], "question": case["question"], "trial": trial,
                       "expected": {k: case[k] for k in ("tool", "args", "clarify") if k in case}, "call": plan.call, "ask": plan.ask, "why": plan.why,
                       "changes": plan.changes, "unverified": plan.unverified, "error": plan.error, "score": score_plan(case, plan)}
                systems[name].append(row)
                if trial == 1:
                    first[name].append(row)
        pairs = [_ask(models, c["question"], facts, trial)[0] for c in v1["cases"]]
        unanswered += sum(bool(p.error) for p in pairs)
        old_scores.append({"model": score_v1(v1["cases"], pairs),
                           "bound": score_v1(v1["cases"], [bind(c["question"], facts, p.call) for c, p in zip(v1["cases"], pairs, strict=True)])})
        answers += [_answer(models, item, plant, facts, trial, v2["plant"]) for item in mock["answers"]]
        if progress:
            print(f"  Keel trial {trial} of {trials} done", flush=True)
    unanswered += sum(bool(a["error"] or a["check_error"]) for a in answers)
    written = [a for a in answers if not a["error"]]
    false = [a for a in written if a["true"] is False]
    true = [a for a in written if a["true"]]
    return {
        **provenance("keel_eval"), "keel_revision": KEEL_REVISION, "models": models.names,
        "prompts": [prompt_id("keel-call-v1"), prompt_id("keel-answer-v1")], "trials": trials, "unanswered": unanswered,
        "plant": v2["plant"], "cases": len(v2["cases"]),
        "v2": {name: summarise(rows) for name, rows in first.items()},
        "v2_all_trials": {name: summarise(rows) for name, rows in systems.items()},
        "v2_unstable_cases": _unstable(systems["model"]),
        "v1": old_scores[0], "v1_trials": old_scores,
        "latency_ms": {"p50": percentile(latency, 0.5), "p95": percentile(latency, 0.95)},
        "rows": first, "answers": answers,
        # What the answer key cannot read, it does not guess. A person has to, and until then the numbers are not final.
        "unread": [f"{r['id']}, trial {r['trial']}: {r['why'][UNREAD]}" for r in systems["model"] if UNREAD in r["ask"]] + [f"{a['sentence']} ({a['why']})" for a in written if a["true"] is None],
        "answer_summary": {"sentences": len(answers), "no_sentence": len(answers) - len(written), "distinct_questions": len(mock["answers"]), "false_sentences": len(false),
                           # When the checker itself fails, it has caught nothing.
                           "false_caught": rate(sum(a["verdict"] != SUPPORTED and not a["check_error"] for a in false), len(false)),
                           "true_kept": rate(sum(a["verdict"] == SUPPORTED for a in true), len(true))},
    }


def _ask(models: Models, question: str, facts: PlantFacts, seed: int) -> tuple[Plan, float | None]:
    try:
        plan, reply = model_plan(models.chat, question, facts, seed)
        if plan.call and not isinstance(plan.call["args"], dict):
            return Plan(None, error="Arguments are not an object"), reply.latency_ms
        return plan, reply.latency_ms
    except (ModelError, KeyError, json.JSONDecodeError) as error:
        return Plan(None, error=str(error)), None


def _unstable(rows: list[dict[str, Any]]) -> list[str]:
    seen: dict[str, set[str]] = {}
    for r in rows:
        seen.setdefault(r["id"], set()).add(json.dumps(r["call"], sort_keys=True))
    return sorted(k for k, v in seen.items() if len(v) > 1)


def _answer(models: Models, item: dict[str, Any], plant: MockPlant, facts: PlantFacts, seed: int, site: dict[str, Any]) -> dict[str, Any]:
    """The call is known to be right here, so any failure belongs to the sentence."""
    assert validate(item["call"]["tool"], item["call"]["args"]).ok
    rows = plant.execute(item["call"])
    result, key = describe(rows), Key.of(item["question"], item["call"], rows, site)
    base = {"question": item["question"], "call": item["call"], "result": result, "truth": key.value, "unit": key.unit, "trial": seed}
    try:
        reply = models.chat.complete(prompt("keel-answer-v1"), f"REQUEST\n{item['question']}\n\nTOOL RESULT\n{result}", None, seed)
        sentence = " ".join(reply.text.split())
        if not sentence:
            raise ModelError("The model wrote nothing")
    except ModelError as error:
        return {**base, "sentence": "", "true": False, "why": "", "verdict": "insufficient", "claims": [], "error": str(error), "check_error": None}
    clock = f"Clock: {facts.site.plant.clock.isoformat()}. Readings older than one hour are stale."
    evidence = {"e1": result, "e2": clock, "e3": facts.text}      # e3 says which boiler "the north boiler" is
    decision = verify({"domain": "keel", "proposal": sentence, "evidence": evidence, "citations": list(evidence)},
                      GroundingJudge(models, seed))
    judged = key.judge(sentence)
    return {**base, "sentence": sentence, "true": judged.true, "why": judged.why, "verdict": decision.verdict, "error": None, "check_error": decision.error,
            "claims": [{"text": c.text, "verdict": c.verdict, "reason_code": c.reason_code, "explanation": c.explanation} for c in decision.claims]}
