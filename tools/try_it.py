"""Answers one claim from a GitHub issue with the complete system. Runs in .github/workflows/try-it.yml, on a machine without a graphics card.

    python tools/try_it.py event.json answer.md      the payload of the event that started the workflow

Whatever stands in the issue was written by a stranger. It reaches this file as data and never as part of a command, it is
cut off at a length that one run can read, and nothing of it is shown again in a way that could notify somebody or run.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from proofline.engine import verify
from proofline.grounding import GroundingJudge
from proofline.llm import Models
from proofline.model import LABELS
from proofline.runner import code_id

CLAIM, EVIDENCE = 500, 6000       # characters
STAGES = {"passed": "nothing against it", "doubted": "a doubt", "refused": "refused", "silent": "nothing to say"}
EMPTY = "_No response_"             # what GitHub writes for a field that was left out


class Incomplete(ValueError):
    pass


def fields(body: str) -> dict[str, str]:
    """An issue form comes as headings with a text under each."""
    parts = re.split(r"^### (.+?)\s*$", body.replace("\r\n", "\n"), flags=re.M)[1:]
    return {name.strip().lower(): "" if text.strip() == EMPTY else text.strip() for name, text in zip(parts[::2], parts[1::2], strict=True)}


def case_of(event: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """The case, and the verdict that its author expects."""
    given = {k: str(v or "") for k, v in event["inputs"].items()} if event.get("inputs") else fields(event["issue"].get("body") or "")
    claim, evidence, expected = (" ".join(given.get("claim", "").split()), given.get("evidence", "").strip(), given.get("expected", "").strip().lower())
    if not claim or not evidence:
        raise Incomplete("A claim and its evidence are needed, each under its own heading.")
    if len(claim) > CLAIM or len(evidence) > EVIDENCE:
        raise Incomplete(f"One run reads a claim of up to {CLAIM} characters and evidence of up to {EVIDENCE:,}.")
    resume = "résumé" in given.get("what is it about?", given.get("about", "résumé")).lower()
    return {"domain": "resume" if resume else "general", "proposal": claim, "evidence": {"e1": evidence}, "citations": ["e1"]}, expected if expected in LABELS else ""


def shown(text: str) -> str:
    """As an indented block, which is shown and never read as mark-up. An @name in it notifies nobody."""
    return "\n".join("    " + line.replace("@", "@\u200b") for line in text.splitlines() or [""])


def answer(case: dict[str, Any], expected: str, models: Models) -> str:
    decision = verify(case, GroundingJudge(models))
    if decision.error:
        return f"The model gave no usable answer, so there is no verdict: {decision.error.split(':')[0]}."
    compared = "" if not expected else f" You expected *{expected}*, so " + ("we agree." if expected == decision.verdict else "**one of us is wrong**. If it is Proofline, this belongs into its next set of cases.")
    parts = [f"**{decision.verdict.capitalize()}.**{compared}", shown(case["proposal"])]
    for claim in decision.claims:
        parts += [f"*{claim.verdict.capitalize()}*, decided by `{claim.decided_by}`:", shown(claim.explanation)]
        parts += ["resting on", *(shown(q.text) for q in claim.quotes)] if claim.quotes else []
    stages = [f"| {s.stage} | {STAGES.get(s.outcome, s.outcome)} | {s.full + s.brief or ''} | {s.ms / 1000:.1f} |" for s in decision.trace]
    parts.append("\n".join(["| Stage | Outcome | Questions to the model | Seconds |", "| --- | --- | ---: | ---: |", *stages]))
    return "\n\n".join([*parts, f"The complete system, code `{code_id('approaches')}`, on a processor without a graphics card. There it takes minutes. The times in the report were measured on a graphics card."]) + "\n"


def main() -> int:
    event, target = json.loads(Path(sys.argv[1]).read_text("utf-8")), Path(sys.argv[2])
    try:
        case, expected = case_of(event)
    except Incomplete as problem:
        target.write_text(f"{problem}\n", "utf-8")
        return 0
    models = Models.load(max_calls=30, store=None)
    for session in (models.grounding, models.brief):
        session.provider.timeout = 900
    target.write_text(answer(case, expected, models), "utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
