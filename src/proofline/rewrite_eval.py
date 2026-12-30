"""Compares two ways to strengthen a résumé line: one direct request, and Proofline's write, check, repair loop.

Whether a rewrite is *better* is for people to say, so this only measures what can be checked and writes a blind sheet.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from .llm import Session, prompt_id
from .rewrite import ACCEPT, ASK, REPAIRED, Rewriter
from .runner import ROOT, git
from .stats import rate

STYLES = {"direct": "rewrite-direct-v1", "proofline": "rewrite-v1"}


def load() -> list[dict[str, Any]]:
    return json.loads((ROOT / "evals/rewrite/lines.json").read_text("utf-8"))["lines"]


def shown(style: str, version: dict[str, Any], original: str) -> str:
    """What the applicant would see. Direct prompting shows its text whether or not it can be defended."""
    return original if style == "proofline" and version["status"] == ASK else version["text"]


def summarise(style: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    versions = [(r, v) for r in rows for v in r["versions"]]
    first_ok = sum(v["status"] == ACCEPT for _, v in versions)
    repaired = sum(v["status"] == REPAIRED for _, v in versions)
    usable = versions if style == "direct" else [(r, v) for r, v in versions if v["status"] != ASK]
    changed = [v for r, v in usable if " ".join(shown(style, v, r["original"]).split()).lower() != r["original"].lower()]
    return {
        "versions": len(versions), "errors": sum(bool(r["error"]) for r in rows),
        "passed_first_check": rate(first_ok, len(versions)), "repaired": rate(repaired, len(versions) - first_ok if style == "proofline" else 0),
        "asked": rate(sum(v["status"] == ASK for _, v in versions), len(versions)),
        "changed_the_line": rate(len(changed), len(versions)),
        "verified_details_added": sum(v["details"] for _, v in versions if style == "proofline" or v["status"] == ACCEPT),
    }


def evaluate(session: Session, seed: int = 1, progress: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
        "model": session.provider.name, "seed": seed, "prompts": [prompt_id(p) for p in (*STYLES.values(), "repair-v1", "residual-v1")],
        "lines": len(load()), "rows": {}, "summary": {}, "usefulness": None}
    for style, name in STYLES.items():
        rows = []
        for item in load():
            result = Rewriter(session, seed, name, repairs=style != "direct").run(item["line"], item["evidence"]).to_dict()
            rows.append({"id": item["id"], "evidence": item["evidence"], **result})
        out["rows"][style], out["summary"][style] = rows, summarise(style, rows)
        if progress:
            print(f"  rewrite, {style}: {len(rows)} lines done", flush=True)
    return out
