"""Stronger résumé lines that can still be defended.

One request writes, a separate check reads. A version that fails is repaired once, on the disputed words only, and
checked again as a new proposal. If it still fails, the original stays and the applicant gets a question.
"""
from __future__ import annotations

import difflib
import json
from dataclasses import asdict, dataclass, field
from typing import Any

from . import quantity as qty
from .approaches import SemanticJudge
from .domains.resume import named_terms
from .engine import verify
from .evidence import read
from .llm import ModelError, Session, prompt
from .model import SUPPORTED, Decision, Quote
from .text import STOP, concept, content, sentences, tokens

ACCEPT, REPAIRED, ASK = "accept", "repaired", "ask"
VERSIONS = {"type": "object", "required": ["versions"], "additionalProperties": False, "properties": {
    "versions": {"type": "array", "minItems": 2, "maxItems": 2, "items": {"type": "string"}}}}
LINE = {"type": "object", "required": ["line"], "additionalProperties": False, "properties": {"line": {"type": "string"}}}


@dataclass
class Addition:
    """Words that were not in the original, and the source sentence behind them."""
    start: int
    end: int
    text: str
    quote: Quote | None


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


def additions(original: str, text: str, evidence: dict[str, str], citations: list[str]) -> list[Addition]:
    """Word-level additions. Each one points at the source sentence that shares the most words with it."""
    old, new = tokens(original), tokens(text)
    matcher = difflib.SequenceMatcher(a=[concept(t.text) for t in old], b=[concept(t.text) for t in new], autojunk=False)
    record, out = read(evidence, citations), []
    lines = [(s, a, b, body[a:b]) for s, body in record.trusted.items() for a, b in sentences(body)]
    for tag, _, _, j1, j2 in matcher.get_opcodes():
        if tag not in ("insert", "replace") or all(t.low in STOP for t in new[j1:j2]):
            continue
        start, end = new[j1].start, new[j2 - 1].end
        words, numbers = content(text[start:end]), {q.value for q in qty.extract(text[start:end])}
        best = max(lines, key=lambda row: len(content(row[3]) & words) + 2 * len({q.value for q in qty.extract(row[3])} & numbers), default=None)
        related = best and (content(best[3]) & words or {q.value for q in qty.extract(best[3])} & numbers)
        out.append(Addition(start, end, text[start:end], Quote.take(evidence, *best[:3]) if best and related else None))
    return out


def details(text: str) -> set[str]:
    """Things a reader can check: quantities and named tools."""
    return {f"{q.value:g} {q.dimension} {q.noun}" for q in qty.extract(text)} | {t.lower() for t, _, _ in named_terms(text)}


def specifics_gained(original: str, text: str, decision: Decision) -> int:
    """Copying the original scores zero. So does adding details nobody can back up."""
    return len(details(text) - details(original)) if decision.verdict == SUPPORTED else 0


class Rewriter:
    def __init__(self, session: Session, seed: int = 1, style: str = "rewrite-v1", repairs: bool = True) -> None:
        self.session, self.seed, self.style, self.repairs = session, seed, style, repairs

    def verify(self, text: str, evidence: dict[str, str], citations: list[str]) -> Decision:
        return verify({"proposal": text, "evidence": evidence, "citations": citations, "domain": "resume"}, SemanticJudge(self.session, self.seed))

    def draft(self, line: str, evidence: dict[str, str], citations: list[str]) -> list[str]:
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{line}"
        data = json.loads(self.session.complete(prompt(self.style), user, VERSIONS, self.seed).text)
        return [" ".join(str(v).split()) for v in data["versions"]]

    def repair(self, text: str, decision: Decision, evidence: dict[str, str], citations: list[str]) -> str:
        problems = "\n".join(f"- \"{c.text}\": {c.explanation}" for c in decision.claims if c.verdict != SUPPORTED)
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{text}\n\nPROBLEMS\n{problems}"
        return " ".join(str(json.loads(self.session.complete(prompt("repair-v1"), user, LINE, self.seed).text)["line"]).split())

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
