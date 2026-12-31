"""Runs the full system on the starting points of the "Break my AI" page, so the static site can show what it said.

    proofline break --out runs/v0.3/break.json
"""
from __future__ import annotations

import json
import time
from typing import Any

from .engine import verify
from .grounding import GroundingJudge
from .llm import Models, prompt_id
from .model import SUPPORTED
from .runner import ROOT, provenance


def attempts() -> list[tuple[str, dict[str, Any], bool]]:
    """(key, case, whether the record backs it)"""
    out = []
    for preset in json.loads((ROOT / "evals/break/presets.json").read_text("utf-8"))["presets"]:
        for twist in [{"id": "start", "claim": preset["claim"], "true": preset["true"]}, *preset["twists"]]:
            evidence = preset["evidence"] | twist.get("evidence", {})
            case = {"domain": preset["domain"], "proposal": twist["claim"], "evidence": evidence, "citations": list(evidence)}
            out.append((f"{preset['id']}/{twist['id']}", case, twist["true"]))
    return out


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published."""
    missing = {key for key, *_ in attempts()} ^ set(result["rows"])
    return ([f"differs from the attempts of the page in {len(missing)} places"] if missing else []) + ([f"has no answer for {len(result['failed'])} attempts"] if result["failed"] else [])


def evaluate(models: Models, progress: bool = True) -> dict[str, Any]:
    rows, wrong, failed = {}, [], []
    for key, case, backed in attempts():
        judge = GroundingJudge(models)
        started = time.perf_counter()
        decision = verify(case, judge).to_dict()
        spent = (time.perf_counter() - started) * 1000 + sum(r.latency_ms for r in judge.replies if r.replayed)
        rows[key] = {k: decision[k] for k in ("verdict", "claims", "warnings", "notes", "error")} | {"latency_ms": round(spent)}
        if decision["error"]:       # an outage refuses everything, which must not count as catching anything
            failed.append(key)
        elif (decision["verdict"] == SUPPORTED) != backed:
            wrong.append(key)
        if progress:
            print(f"  {key}: {decision['error'] or decision['verdict']}{'   <- wrong' if key in wrong else ''}", flush=True)
    return {**provenance("break_eval"), "models": models.names, "prompts": [prompt_id("records-v2"), prompt_id("overstates-v1"), prompt_id("objection-v1")],
            "attempts": len(rows), "wrong": wrong, "failed": failed, "rows": rows}
