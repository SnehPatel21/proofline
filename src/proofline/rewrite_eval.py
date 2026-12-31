"""Compares two ways to strengthen a résumé line: one direct request, and Proofline's write, check, repair loop.

Whether a rewrite is *better* is for people to say, so this only counts what can be checked. `proofline review sheets`
writes the blind sheet for the rest.
"""
from __future__ import annotations

import json
from typing import Any

from .llm import Models, prompt_id
from .model import SUPPORTED
from .rewrite import ASK, DIRECT, REPAIRED, Rewriter
from .runner import ROOT, provenance
from .stats import rate

STYLES = {"direct": DIRECT, "proofline": "rewrite-v2"}


def load() -> list[dict[str, Any]]:
    return json.loads((ROOT / "evals/rewrite/lines.json").read_text("utf-8"))["lines"]


def summarise(style: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    offered = [[v for v in r["versions"] if v["status"] != ASK] for r in rows]
    shown = [v for r in rows for v in r["versions"]] if style == "direct" else sum(offered, [])      # a direct prompt shows its text whether or not it can be defended
    return {
        "errors": sum(bool(r["error"]) for r in rows),
        "passed_first_check": rate(sum(r["drafts_passed"] for r in rows), sum(r["drafts"] for r in rows)),
        "repaired": rate(sum(v["status"] == REPAIRED for r in offered for v in r), sum(r["repairs"] for r in rows)),
        "shown_without_backing": rate(sum(v["decision"]["verdict"] != SUPPORTED for v in shown), len(shown)),
        "left_with_a_question": rate(sum(not r for r in offered) if style == "proofline" else 0, len(rows) if style == "proofline" else 0),
        "verified_details_added": sum(v["details"] for r in offered for v in r),
    }


def originals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What Proofline made of the lines before anybody rewrote them."""
    approved = {kind: [r["original_decision"]["verdict"] == SUPPORTED for r in rows if r["kind"] == kind] for kind in ("overstated", "weak")}
    return {"overstated_stopped": rate(approved["overstated"].count(False), len(approved["overstated"])), "true_recognised": rate(sum(approved["weak"]), len(approved["weak"]))}


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published."""
    ids = [item["id"] for item in load()]
    found = [f"leaves out lines of {style}" for style in STYLES if [r["id"] for r in result["rows"].get(style, [])] != ids]
    return found + [f"has no answer for {s['errors']} lines of {style}" for style, s in result["summary"].items() if s["errors"]]


def evaluate(models: Models, seed: int = 1, progress: bool = True) -> dict[str, Any]:
    lines = load()
    out: dict[str, Any] = {
        **provenance("rewrite_eval"), "models": models.names, "seed": seed,
        "prompts": [prompt_id(p) for p in (*STYLES.values(), "repair-v1", "records-v2", "overstates-v1", "objection-v1")],
        "lines": len(lines), "rows": {}, "summary": {}, "usefulness": None}
    for style, name in STYLES.items():
        rows = [{"id": item["id"], "kind": item["kind"], "evidence": item["evidence"], **Rewriter(models, seed, name).run(item["line"], item["evidence"]).to_dict()} for item in lines]
        out["rows"][style], out["summary"][style] = rows, summarise(style, rows)
        if progress:
            print(f"  rewrite, {style}: {len(rows)} lines done", flush=True)
    return out | {"originals": originals(out["rows"]["proofline"])}
