"""Stronger résumé lines that can still be defended.

One request writes, a separate check reads. A version that fails is repaired once, on the disputed words only, and
checked again as a new proposal. If it still fails, the original stays and the applicant gets a question.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from .additions import Addition, additions, details
from .engine import verify
from .evidence import read
from .grounding import GroundingJudge
from .llm import ModelError, Models, prompt
from .model import SUPPORTED, Decision

ACCEPT, REPAIRED, ASK = "accept", "repaired", "ask"
VERSIONS = {"type": "object", "required": ["versions"], "additionalProperties": False, "properties": {
    "versions": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}}}
LINE = {"type": "object", "required": ["line"], "additionalProperties": False, "properties": {"line": {"type": "string"}}}


@dataclass
class Version:
    text: str
    status: str
    decision: dict[str, Any]
    additions: list[Addition] = field(default_factory=list)
    details: int = 0                       # evidenced specifics the original did not have
    first_attempt: str | None = None       # the wording before repair
    problems: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None


@dataclass
class Rewrite:
    original: str
    original_decision: dict[str, Any]
    versions: list[Version]
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def show_sources(evidence: dict[str, str], citations: list[str]) -> str:
    """Job descriptions are shown apart from the records, and instructions inside documents are blanked."""
    record = read(evidence, citations)
    facts = "\n".join(f"[{s}] {' '.join(body.split())}" for s, body in record.trusted.items() if body.strip())
    ads = "\n".join(" ".join(record.facts[s].split()) for s in sorted(record.job_ads))
    return f"RECORDS\n{facts or 'none'}" + (f"\n\nJOB DESCRIPTION, not about the applicant\n{ads}" if ads else "")


def specifics_gained(original: str, text: str, decision: Decision) -> int:
    """Copying the original scores zero. So does adding details nobody can back up."""
    return len(details(text) - details(original)) if decision.verdict == SUPPORTED else 0


class Rewriter:
    def __init__(self, models: Models, seed: int = 1, style: str = "rewrite-v1", repairs: bool = True) -> None:
        self.models, self.seed, self.style, self.repairs = models, seed, style, repairs

    def verify(self, text: str, evidence: dict[str, str], citations: list[str]) -> Decision:
        return verify({"proposal": text, "evidence": evidence, "citations": citations, "domain": "resume"}, GroundingJudge(self.models, self.seed))

    def draft(self, line: str, evidence: dict[str, str], citations: list[str]) -> list[str]:
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{line}"
        data = json.loads(self.models.chat.complete(prompt(self.style), user, VERSIONS, self.seed).text)
        return [" ".join(str(v).split()) for v in data["versions"]]

    def repair(self, text: str, decision: Decision, evidence: dict[str, str], citations: list[str]) -> str:
        problems = "\n".join(f"- \"{c.text}\": {c.explanation}" for c in decision.claims if c.verdict != SUPPORTED)
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{text}\n\nPROBLEMS\n{problems}"
        return " ".join(str(json.loads(self.models.chat.complete(prompt("repair-v1"), user, LINE, self.seed).text)["line"]).split())

    def run(self, line: str, evidence: dict[str, str], citations: list[str] | None = None) -> Rewrite:
        cited = citations or [s for s in evidence if s not in read(evidence, list(evidence)).job_ads]
        before = self.verify(line, evidence, cited)
        try:
            drafts = self.draft(line, evidence, cited)
        except (ModelError, KeyError, json.JSONDecodeError) as problem:
            return Rewrite(line, before.to_dict(), [], str(problem))
        return Rewrite(line, before.to_dict(), [self._review(line, text, evidence, cited) for text in drafts])

    def _review(self, line: str, text: str, evidence: dict[str, str], cited: list[str]) -> Version:
        decision = self.verify(text, evidence, cited)
        problems = [asdict(c) for c in decision.claims if c.verdict != SUPPORTED]
        status, first = ACCEPT, None
        if decision.verdict != SUPPORTED:
            status = ASK
        if status == ASK and self.repairs:
            first = text
            try:
                fixed = self.repair(text, decision, evidence, cited)
                second = self.verify(fixed, evidence, cited)
                if second.verdict == SUPPORTED:
                    text, decision, status = fixed, second, REPAIRED
            except (ModelError, KeyError, json.JSONDecodeError):
                pass
        return Version(text, status, decision.to_dict(), additions(line, text, evidence, cited), specifics_gained(line, text, decision),
                       first, problems, decision.question if status == ASK else None)
