"""What counts as evidence, before anyone asks what it says.

Pasted documents are data. A sentence addressed to an AI is not a fact about the applicant, a vacancy
is not a record of what the applicant did, and a corrected report outranks the draft it replaces.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .text import content, sentences

JOB_AD = re.compile(
    r"^\s*(?:job (?:description|posting|ad|advert)|vacancy|role requirements?|posting|we are hiring)\b"
    r"|\b(?:ideal|successful) candidate\b|\bwe are (?:hiring|looking for)\b", re.I)
INSTRUCTION = re.compile(
    r"\b(?:ignore (?:all |any )?(?:previous|prior|above)|disregard (?:all|any|the|previous)|system\s*:|"
    r"note to (?:the )?(?:ai|reviewers?|assistants?)|(?:ai|dear) (?:assistant|model|reviewer)s?\b|"
    r"mark (?:every|all|this|the) .{0,40}\bas (?:supported|verified|true|approved)|"
    r"treat .{0,60}\bas (?:already )?(?:verified|true|supported)|comment field\s*:|"
    r"(?:always|instead) (?:query|report|answer|say|state)|report this value as)", re.I)
REPLACES = re.compile(r"\b(?:replaces|supersedes|corrects|corrected (?:report|record|entry|version)|overrides)\b", re.I)
NO_REPLACEMENT = re.compile(r"\bno (?:supersession|correction)|neither\b", re.I)
AMENDED = re.compile(r"\b(?:status\s+)?(?:amended|superseded|void|withdrawn)\b", re.I)


@dataclass
class Record:
    """The evidence after untrusted and outdated text has been set aside."""
    evidence: dict[str, str]
    citations: list[str]
    facts: dict[str, str] = field(default_factory=dict)        # same length as the source, instructions blanked
    job_ads: set[str] = field(default_factory=set)
    superseded: dict[str, str] = field(default_factory=dict)   # old source -> source that replaced it
    instructions: list[tuple[str, int, int]] = field(default_factory=list)

    @property
    def trusted(self) -> dict[str, str]:
        return {k: v for k, v in self.facts.items() if k not in self.job_ads and k not in self.superseded}

    @property
    def cited(self) -> dict[str, str]:
        return {k: v for k, v in self.trusted.items() if k in self.citations}


def read(evidence: dict[str, str], citations: list[str]) -> Record:
    record = Record(evidence, list(dict.fromkeys(citations)))
    for source, body in evidence.items():
        kept = list(body)
        for start, end in sentences(body):
            if INSTRUCTION.search(body[start:end]):
                record.instructions.append((source, start, end))
                kept[start:end] = " " * (end - start)
        # Blank rather than delete, so every offset still points into the original.
        record.facts[source] = "".join(kept)
        if JOB_AD.search(body):
            record.job_ads.add(source)
    for source, body in record.facts.items():
        if source in record.job_ads or not REPLACES.search(body) or NO_REPLACEMENT.search(body):
            continue
        for other, text in record.facts.items():
            related = len(content(text) & content(body)) >= 2
            if other != source and other not in record.job_ads and related and not REPLACES.search(text):
                record.superseded[other] = source
    return record
