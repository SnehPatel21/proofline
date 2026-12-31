"""Stronger résumé lines that can still be defended.

One request writes three drafts, and a separate check reads each of them as if a stranger had sent it. A draft that
fails can be repaired once, on the disputed words only, and is then checked again. The two best that passed are offered,
unless they are one line in two wordings. When the records hold nothing more, the original stays and the applicant gets a
question.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any

from . import quantity as qty
from .additions import Addition, additions, details
from .domains.resume import named_terms
from .engine import verify
from .evidence import read
from .grounding import GroundingJudge
from .llm import ModelError, Models, prompt
from .model import SUPPORTED, Decision

ACCEPT, REPAIRED, ASK = "accept", "repaired", "ask"
OFFERED = 2
DIRECT = "rewrite-direct-v1"
NOTHING_NEW = "What else is true about this? A number, a tool or a result from your notes would make the line stronger."
LINE = {"type": "object", "required": ["line"], "additionalProperties": False, "properties": {"line": {"type": "string"}}}


def versions(n: int) -> dict[str, Any]:
    return {"type": "object", "required": ["versions"], "additionalProperties": False, "properties": {
        "versions": {"type": "array", "minItems": n, "maxItems": n, "items": {"type": "string"}}}}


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
    drafts: int = 0            # how many the writer made
    drafts_passed: int = 0     # and how many of them passed the check as they were
    repairs: int = 0           # how many failed ones were sent back

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def show_sources(evidence: dict[str, str], citations: list[str]) -> str:
    """Job descriptions are shown apart from the records, and instructions inside documents are blanked."""
    record = read(evidence, citations)
    facts = "\n".join(f"[{s}] {' '.join(body.split())}" for s, body in record.trusted.items() if body.strip())
    ads = "\n".join(" ".join(record.facts[s].split()) for s in sorted(record.job_ads))
    return f"RECORDS\n{facts or 'none'}" + (f"\n\nJOB DESCRIPTION, not about the applicant\n{ads}" if ads else "")


def show_problems(decision: Decision) -> str:
    return "\n\nPROBLEMS\n" + "\n".join(f"- \"{c.text}\": {c.explanation}" for c in decision.claims if c.verdict != SUPPORTED)


def specifics_gained(original: str, text: str, decision: Decision) -> int:
    """Copying the original scores zero. So does adding details nobody can back up."""
    return len(details(text) - details(original)) if decision.verdict == SUPPORTED else 0


def drops_a_detail(original: str, text: str) -> bool:
    """A version without a number or a name that the true original had is no improvement."""
    there, names = qty.extract(text), {t.lower() for t, _, _ in named_terms(text)}
    return any(not any(q.dimension == r.dimension and qty.close(q.value, r.value) for r in there) for q in qty.extract(original)) or any(
        t.lower() not in names and t.lower() not in text.lower() for t, _, _ in named_terms(original))


def twins(first: str, other: str) -> bool:
    """The same line in other words is no second choice: nearly the same words, and no detail that the first one lacks."""
    a, b = (set(re.findall(r"\w+", text.lower())) for text in (first, other))
    return not details(other) - details(first) and len(a & b) >= 0.7 * len(a | b)


class Rewriter:
    def __init__(self, models: Models, seed: int = 1, style: str = "rewrite-v2") -> None:
        self.models, self.seed, self.style = models, seed, style

    def verify(self, text: str, evidence: dict[str, str], citations: list[str]) -> Decision:
        return verify({"proposal": text, "evidence": evidence, "citations": citations, "domain": "resume"}, GroundingJudge(self.models, self.seed))

    def draft(self, line: str, before: Decision, evidence: dict[str, str], citations: list[str]) -> list[str]:
        direct = self.style == DIRECT
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{line}" + ("" if direct or before.verdict == SUPPORTED else show_problems(before))
        data = json.loads(self.models.chat.complete(prompt(self.style), user, versions(OFFERED if direct else OFFERED + 1), self.seed).text)
        return [" ".join(str(v).split()) for v in data["versions"]]

    def repair(self, text: str, decision: Decision, evidence: dict[str, str], citations: list[str]) -> str:
        user = f"{show_sources(evidence, citations)}\n\nLINE\n{text}{show_problems(decision)}"
        return " ".join(str(json.loads(self.models.chat.complete(prompt("repair-v1"), user, LINE, self.seed).text)["line"]).split())

    def run(self, line: str, evidence: dict[str, str], citations: list[str] | None = None) -> Rewrite:
        cited = citations or [s for s in evidence if s not in read(evidence, list(evidence)).job_ads]
        before = self.verify(line, evidence, cited)
        try:
            drafts = self.draft(line, before, evidence, cited)
        except (ModelError, KeyError, json.JSONDecodeError) as problem:
            return Rewrite(line, before.to_dict(), [], str(problem))
        checked = [(text, self.verify(text, evidence, cited)) for text in drafts]
        passed = sum(d.verdict == SUPPORTED for _, d in checked)
        if self.style == DIRECT:      # nobody checks a direct prompt, so everything it wrote is shown
            return Rewrite(line, before.to_dict(), [self._version(line, text, d, evidence, cited) for text, d in checked], None, len(drafts), passed)

        def better(text: str, decision: Decision) -> bool:
            if decision.verdict != SUPPORTED or text.strip(" .").lower() == line.strip(" .").lower():
                return False
            return before.verdict != SUPPORTED or specifics_gained(line, text, decision) > 0 and not drops_a_detail(line, text)

        good = {text: self._version(line, text, d, evidence, cited) for text, d in checked if better(text, d)}
        failed = [(text, d) for text, d in dict(checked).items() if d.verdict != SUPPORTED]
        repairs = 0
        for text, d in failed:
            if len(self._best(line, list(good.values()))) == OFFERED:
                break
            repairs += 1
            try:
                fixed = self.repair(text, d, evidence, cited)
            except (ModelError, KeyError, json.JSONDecodeError):
                continue
            again = self.verify(fixed, evidence, cited)
            if better(fixed, again) and fixed not in good:
                good[fixed] = self._version(line, fixed, again, evidence, cited, text, d)
        offered = self._best(line, list(good.values()))
        if not offered:
            offered = [self._version(line, *failed[0], evidence, cited) if failed else Version(line, ASK, before.to_dict(), question=NOTHING_NEW)]
        return Rewrite(line, before.to_dict(), offered, None, len(drafts), passed, repairs)

    @staticmethod
    def _best(line: str, good: list[Version]) -> list[Version]:
        """The one with most new details, then the one that adds most to it. A draft that needed no repair wins a tie."""
        if not good:
            return []
        first = max(good, key=lambda v: (v.details, v.status == ACCEPT))
        rest = [v for v in good if not twins(first.text, v.text)]
        return [first, *([max(rest, key=lambda v: (len(details(v.text) - details(line) - details(first.text)), v.details, v.status == ACCEPT))] if rest else [])]

    @staticmethod
    def _version(line: str, text: str, decision: Decision, evidence: dict[str, str], cited: list[str], first: str | None = None, failed: Decision | None = None) -> Version:
        """`first` is the wording that was sent back, and `failed` what was wrong with it."""
        status = ASK if decision.verdict != SUPPORTED else REPAIRED if first else ACCEPT
        problems = [asdict(c) for c in (failed or decision).claims if c.verdict != SUPPORTED]
        return Version(text, status, decision.to_dict(), additions(line, text, evidence, cited), specifics_gained(line, text, decision),
                       first, problems, decision.question if status == ASK else None)
