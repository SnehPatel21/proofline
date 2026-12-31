"""Compares ways to strengthen a résumé line.

    A      a basic prompt. It asks for a stronger and more impressive line, as people do, and does not mention the truth
    B      a careful prompt. It asks for what the notes say and nothing else
    C      the drafts of B, without those that a typed check objects to
    D      the drafts of B, without those that the full check does not approve
    loop   what the product does: B is also told what is wrong with the line, a failed draft is repaired once, two are offered

C and D take drafts away and write nothing, so B, C and D are compared on the same sentences. What a filter costs can be
counted here: drafts, lines that end up with nothing, seconds. Whether the drafts that pass are true and worth using is
not for Proofline to say, because it chose them. `proofline review sheets` writes a blind sheet for people.
"""
from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Callable
from typing import Any, TypeVar

from .additions import details
from .engine import Options, verify
from .llm import ModelError, Models, prompt_id
from .model import SUPPORTED, Decision
from .rewrite import ASK, CAREFUL, DRAFTS, Rewriter, about_the_applicant
from .runner import ROOT, provenance
from .stats import percentile, rate

CONDITIONS = {
    "A": "Basic prompt", "B": "Careful prompt", "C": "Careful prompt, then the typed checks", "D": "Careful prompt, then the full check",
    "loop": "The product: careful prompt, full check, one repair",
}
WRITTEN_BY = {"A": "rewrite-direct-v1", "B": CAREFUL}
TYPED = Options(silence_approves=True, doubts_decide=True)        # no model: what no check objects to passes
T = TypeVar("T")


def load() -> list[dict[str, Any]]:
    return [{**line, "set": path.stem} for path in sorted((ROOT / "evals/rewrite").glob("*.json")) for line in json.loads(path.read_text("utf-8"))["lines"]]


def timed(writer: Rewriter, work: Callable[[], T]) -> tuple[T, float]:
    """The result, and how many milliseconds code and models took. A stored reply counts with the time it took when it was first given."""
    started, before = time.perf_counter(), len(writer.replies)
    result = work()
    return result, round((time.perf_counter() - started) * 1000 + sum(r.latency_ms for r in writer.replies[before:] if r.replayed), 1)


def told(decision: Decision, ms: float) -> dict[str, Any]:
    """What a check said about one draft: enough to follow it, without the trace."""
    against = next((c for c in decision.claims if c.verdict != SUPPORTED), None)
    return {"verdict": decision.verdict, "code": against.reason_code if against else "", "why": against.explanation if against else "", "error": decision.error, "ms": ms}


def draft_id(line: str, text: str) -> str:
    """Says nothing about who wrote it."""
    return "d-" + hashlib.sha256("|".join(("proofline", "draft", line, text)).encode()).hexdigest()[:10]


def shown_in(draft: dict[str, Any]) -> list[str]:
    """The conditions under which an applicant gets to see this draft."""
    careful = "B" in draft["by"]
    return [name for name, seen in (("A", "A" in draft["by"]), ("B", careful), ("C", careful and draft["typed"]["verdict"] == SUPPORTED),
                                    ("D", careful and draft["full"]["verdict"] == SUPPORTED), ("loop", "loop" in draft["by"])) if seen]


def one_line(writer: Rewriter, row: dict[str, Any]) -> None:
    """Checks what was written for this line, and lets the product try it."""
    evidence, cited = row["evidence"], about_the_applicant(row["evidence"])
    drafts: dict[str, dict[str, Any]] = {}
    for name in WRITTEN_BY:
        for text in row["written"][name]:
            drafts.setdefault(text, {"id": draft_id(row["id"], text), "text": text, "by": []})["by"] += [] if name in drafts[text]["by"] else [name]
    for text, draft in drafts.items():
        def typed(text: str = text) -> Decision:
            return verify({"proposal": text, "evidence": evidence, "citations": cited, "domain": "resume"}, None, TYPED)

        def full(text: str = text) -> Decision:
            return writer.verify(text, evidence, cited)
        draft["typed"], draft["full"] = told(*timed(writer, typed)), told(*timed(writer, full))
    result, ms = timed(writer, lambda: writer.run(row["line"], evidence))
    row["loop"], row["ms"]["loop"] = result.to_dict(), ms
    for version in result.versions:
        if version.status != ASK:
            drafts.setdefault(version.text, {"id": draft_id(row["id"], version.text), "text": version.text, "by": []})["by"].append("loop")
    for draft in drafts.values():
        draft["new_details"] = sorted(details(draft["text"]) - details(row["line"]))       # whether or not the notes have them
    row["drafts"] = list(drafts.values())
    row["errors"] += [e for e in (result.error, *(d["full"]["error"] for d in row["drafts"] if "full" in d)) if e]


def seconds(row: dict[str, Any], name: str) -> float:
    """What one line costs an applicant who waits for it."""
    checks = {"C": "typed", "D": "full"}.get(name)
    return (row["ms"]["B" if checks else name] + (sum(d[checks]["ms"] for d in row["drafts"] if "B" in d["by"]) if checks else 0)) / 1000


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for name in CONDITIONS:
        shown = [[d for d in row["drafts"] if name in shown_in(d)] for row in rows]
        waits, drafts = [seconds(row, name) for row in rows], sum(shown, [])
        out[name] = {"drafts": len(drafts), "lines_served": rate(sum(bool(s) for s in shown), len(rows)), "new_details_each": round(sum(len(d["new_details"]) for d in drafts) / len(drafts), 2) if drafts else None,
                     "seconds": {"p50": round(percentile(waits, 0.5), 2), "p95": round(percentile(waits, 0.95), 2)}}
    for name in WRITTEN_BY:       # what Proofline thinks of them. This is its opinion and not the truth
        mine = [d for row in rows for d in row["drafts"] if name in d["by"]]
        typed, full = ([d[check]["verdict"] == SUPPORTED for d in mine] for check in ("typed", "full"))
        out[name] |= {"typed_check_objects": rate(typed.count(False), len(mine)), "full_check_refuses": rate(full.count(False), len(mine)),
                      "only_the_model_objects": sum(t and not f for t, f in zip(typed, full, strict=True)), "doubt_settled_by_the_model": sum(f and not t for t, f in zip(typed, full, strict=True))}
    loop = [row["loop"] for row in rows]
    out["loop"] |= {"repaired": rate(sum(v["status"] == "repaired" for r in loop for v in r["versions"]), sum(r["repairs"] for r in loop)),
                    "left_with_a_question": rate(sum(all(v["status"] == ASK for v in r["versions"]) for r in loop), len(loop))}
    return out


def originals(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """What Proofline made of the lines before anybody rewrote them."""
    approved = {kind: [r["loop"]["original_decision"]["verdict"] == SUPPORTED for r in rows if r["kind"] == kind] for kind in ("overstated", "weak")}
    return {"overstated_stopped": rate(approved["overstated"].count(False), len(approved["overstated"])), "true_recognised": rate(sum(approved["weak"]), len(approved["weak"]))}


def in_figures(rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {"lines": len(rows), "summary": summarise(rows), "originals": originals(rows)}


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published."""
    ids, rows = [item["id"] for item in load()], result["rows"]
    found = [] if [r["id"] for r in rows] == ids else ["leaves out lines"]
    found += [f"has no answer for {bad} lines"] if (bad := sum(bool(r["errors"]) for r in rows)) else []
    found += ["has too few drafts"] if any(len(r["written"].get(name, [])) != DRAFTS[style] for r in rows for name, style in WRITTEN_BY.items()) else []
    if found:
        return found
    return [] if {key: result[key] for key in ("lines", "summary", "originals")} == json.loads(json.dumps(in_figures(rows))) else ["does not have the summary that its drafts give"]


def evaluate(models: Models, seed: int = 1, progress: bool = True) -> dict[str, Any]:
    made, writer = provenance("rewrite_eval"), Rewriter(models, seed)
    rows: list[dict[str, Any]] = [{**item, "written": {}, "ms": {}, "errors": []} for item in load()]
    # First everything is written and then everything is read, so that a small graphics card changes models only once.
    for name, style in WRITTEN_BY.items():
        for row in rows:
            try:
                row["written"][name], row["ms"][name] = timed(writer, lambda row=row, style=style: writer.draft(style, row["line"], row["evidence"], about_the_applicant(row["evidence"])))
            except (ModelError, KeyError, json.JSONDecodeError) as problem:
                row["written"][name], row["ms"][name] = [], 0.0
                row["errors"].append(f"{name}: {problem}")
        if progress:
            print(f"  {name}: {len(rows)} lines written", flush=True)
    for index, row in enumerate(rows, 1):
        one_line(writer, row)
        if progress and index % 8 == 0:
            print(f"  {index}/{len(rows)} lines checked", flush=True)
    return {**made, "models": models.names, "seed": seed, "prompts": [prompt_id(p) for p in (*WRITTEN_BY.values(), "repair-v1", "records-v2", "overstates-v1", "objection-v1")],
            "conditions": CONDITIONS, **in_figures(rows), "rows": rows}
