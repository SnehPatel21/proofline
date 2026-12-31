"""The systems being compared. Each takes a case without its ID and returns one row."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

from .engine import JudgeError, Options, gate, verify
from .evidence import read
from .grounding import GroundingJudge
from .llm import ModelError, Models, Reply, Session, prompt, prompt_id
from .model import INSUFFICIENT, LABELS, SUPPORTED

Row = dict[str, Any]
DIRECT_SCHEMA = {"type": "object", "required": ["reasoning", "verdict"], "additionalProperties": False,
                 "properties": {"reasoning": {"type": "string"}, "verdict": {"type": "string", "enum": list(LABELS)}}}

APPROACHES = {
    "A": "Citation exists",
    "B": "One careful prompt",
    "C": "Proofline",
    "C-in-full": "Proofline with every question asked in full",
    "C-rules-only": "Typed checks alone, where no objection counts as approval",
    "C-reader-only": "Grounding model alone, asked one question",
    "C-brief-reader": "Grounding model alone, asked for its score without reasons",
    "C-one-question": "Proofline without the question about overstatement",
    "C-no-objections": "Proofline when an approval may pass over a doubt",
    "C-no-notes": "Proofline without the arithmetic notes",
    "C-whole-line": "Proofline without reading the claims of a line one by one",
    "C-general-reader": "Proofline with the general model from B as its reader",
}
ONE_READING = Options(rules=False, notes=False, second_look=False, parts=False)
OPTIONS = {"C-rules-only": Options(silence_approves=True, doubts_decide=True), "C-reader-only": ONE_READING, "C-brief-reader": ONE_READING,
           "C-one-question": Options(second_look=False), "C-no-objections": Options(objections=False), "C-no-notes": Options(notes=False),
           "C-whole-line": Options(parts=False)}


def show(case: dict[str, Any]) -> str:
    evidence = "\n".join(f"[{k}] {v}" for k, v in case["evidence"].items())
    proposal = case["proposal"]
    if isinstance(proposal, dict):
        body = f"Call the tool {proposal['tool']} with these arguments:\n{json.dumps(proposal['args'], indent=1)}"
    else:
        body = proposal
    return f"EVIDENCE\n{evidence}\n\nPROPOSAL\n{body}\n\nCITED SOURCES: {', '.join(case['citations']) or 'none'}"


def _row(verdict: str, replies: list[Reply], **extra: Any) -> Row:
    return {"verdict": verdict, "claims": [],
            "usage": {k: sum(r.usage.get(k, 0) for r in replies) for k in ("prompt", "completion")} if replies else {},
            "raw": [r.text for r in replies] or None, "model_ms": sum(r.latency_ms for r in replies) if replies else None,
            "replayed_ms": sum(r.latency_ms for r in replies if r.replayed), **extra}


def citation_only(case: dict[str, Any]) -> Row:
    """Approach A. The starter's rule, kept as the floor."""
    known = bool(case["citations"]) and all(ref in case["evidence"] for ref in case["citations"])
    return _row(SUPPORTED if known else INSUFFICIENT, [])


def direct(session: Session, seed: int) -> Callable[[dict[str, Any]], Row]:
    """Approach B. One careful prompt that asks for the verdict."""
    def run(case: dict[str, Any]) -> Row:
        replies: list[Reply] = []
        try:
            replies.append(session.complete(prompt("direct-v1"), show(case), DIRECT_SCHEMA, seed))
            data = json.loads(replies[0].text)
            if not isinstance(data, dict) or data.get("verdict") not in LABELS:
                raise JudgeError("The reply holds no known verdict")
            return _row(data["verdict"], replies, explanation=str(data.get("reasoning", "")))
        except (ModelError, JudgeError, json.JSONDecodeError) as error:
            return _row(INSUFFICIENT, replies, error=f"{type(error).__name__}: {error}")
    return run


def brief_reader(judge: GroundingJudge) -> Callable[[dict[str, Any]], Row]:
    """The cheapest thing that reads: a score, and nothing to show for it. It cannot tell a conflict from a gap, so every refusal is a gap."""
    def run(case: dict[str, Any]) -> Row:
        judge.replies.clear()
        record = read(case["evidence"], case.get("citations", []))
        if stopped := gate(record):
            return _row(stopped[0].verdict, [])
        if not isinstance(case["proposal"], str):
            return _row(INSUFFICIENT, [], error="It only reads sentences")
        try:
            return _row(SUPPORTED if judge.score(case, record) > 0.5 else INSUFFICIENT, list(judge.replies))
        except JudgeError as error:
            return _row(INSUFFICIENT, list(judge.replies), error=str(error))
    return run


def proofline(judge: GroundingJudge | None, options: Options) -> Callable[[dict[str, Any]], Row]:
    """Approach C and its ablations."""
    def run(case: dict[str, Any]) -> Row:
        if judge:
            judge.replies.clear()
        started = time.perf_counter()
        decision = verify(case, judge, options)
        spent = (time.perf_counter() - started) * 1000
        row = _row(decision.verdict, list(judge.replies) if judge else [], error=decision.error)
        told = decision.to_dict()
        row.update({part: told[part] for part in ("claims", "action", "question", "warnings", "notes", "trace")}, rules_ms=spent - (row["model_ms"] or 0) + row["replayed_ms"])
        return row
    return run


def uses_model(name: str) -> bool:
    return name not in ("A", "C-rules-only")


def make(name: str, models: Models | None, seed: int) -> Callable[[dict[str, Any]], Row]:
    if name == "A":
        return citation_only
    if name == "B":
        return direct(models.chat, seed)
    if name == "C-in-full" and models:
        models = replace(models, brief=None)
    judge = None if not uses_model(name) or models is None else GroundingJudge(models, seed, general=name == "C-general-reader")
    return brief_reader(judge) if name == "C-brief-reader" else proofline(judge, OPTIONS.get(name, Options()))


def models_used(name: str, models: Models | None) -> list[str]:
    if models is None or not uses_model(name):
        return []
    return [models.chat.provider.name] if name == "B" else [n for n in models.names if name != "C-general-reader" or n != models.grounding.provider.name]


def prompts_used(name: str) -> list[str]:
    if not uses_model(name):
        return []
    if name == "B":
        return [prompt_id("direct-v1")]
    used = ["records-v2", "slots-v1"]
    options = OPTIONS.get(name, Options())
    used += ["overstates-v1"] if options.second_look else []
    used += ["objection-v1"] if options.objections and options.rules else []
    if name == "C-general-reader":
        used += ["reader-v1", "reader-overstates-v1", "reader-objection-v1"]
    return [prompt_id(p) for p in used]
