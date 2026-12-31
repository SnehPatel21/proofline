"""The shapes every part of Proofline passes around."""
from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .trace import Step

SUPPORTED = "supported"
CONTRADICTED = "contradicted"
INSUFFICIENT = "insufficient"
LABELS = (SUPPORTED, CONTRADICTED, INSUFFICIENT)


def source_version(text: str) -> str:
    """Short content hash. A quote taken from an older text stops matching."""
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:12]   # pasted text can hold half an emoji


@dataclass(frozen=True)
class Quote:
    source: str
    version: str
    start: int
    end: int
    text: str

    @classmethod
    def take(cls, evidence: dict[str, str], source: str, start: int, end: int) -> Quote:
        body = evidence[source]
        return cls(source, source_version(body), start, end, body[start:end])

    @classmethod
    def find(cls, evidence: dict[str, str], text: str, sources: list[str] | None = None) -> Quote | None:
        """Locate a quoted string in the evidence. None means the quote is not genuine."""
        # Models often copy the source label along with the passage: "[e1] Built a cache."
        text = re.sub(r"^\s*[\"'“]?\s*\[?e\d+\]?\s*[:.-]?\s+", "", text)
        wanted = " ".join(text.split()).strip(" \"'“”")
        if not wanted:
            return None
        for source in sources if sources is not None else list(evidence):
            body = evidence.get(source, "")
            at = body.lower().find(wanted.lower())
            if at >= 0:
                return cls.take(evidence, source, at, at + len(wanted))
        return None

    def is_genuine(self, evidence: dict[str, str]) -> bool:
        body = evidence.get(self.source)
        return (body is not None and source_version(body) == self.version
                and body[self.start:self.end] == self.text and bool(self.text))


@dataclass
class Claim:
    """One material assertion inside a proposal, with the verdict on that part alone."""
    text: str
    verdict: str
    reason_code: str
    explanation: str
    quotes: list[Quote] = field(default_factory=list)
    start: int = -1
    end: int = -1
    decided_by: str = "rules"
    firm: bool = True   # False marks a doubt: something a check could not find, which a reading model may clear


@dataclass
class Decision:
    verdict: str
    claims: list[Claim]
    action: str
    question: str | None = None
    suggested_rewrite: str | None = None
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)   # arithmetic worked out from the cited sources
    error: str | None = None
    trace: list[Step] = field(default_factory=list)  # every stage in order, with what it found and how long it took

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def roll_up(claims: list[Claim]) -> str:
    """Contradicted beats insufficient, insufficient beats supported, and silence is insufficient."""
    verdicts = {claim.verdict for claim in claims}
    if CONTRADICTED in verdicts:
        return CONTRADICTED
    if INSUFFICIENT in verdicts or not verdicts:
        return INSUFFICIENT
    return SUPPORTED


def action_for(verdict: str) -> str:
    return {SUPPORTED: "accept", CONTRADICTED: "show_diff", INSUFFICIENT: "ask"}[verdict]
