"""One proposal in, one decision out.

Order matters. Untrusted text is set aside first, typed checks run second, and the semantic judge sees what is
left. A judge can never overrule a typed objection, and its approval only counts when its quotes are genuine.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .domains import keel, resume
from .evidence import Record, read
from .model import (
    CONTRADICTED,
    INSUFFICIENT,
    SUPPORTED,
    Claim,
    Decision,
    Quote,
    action_for,
    roll_up,
)
from .quantity import SMALL, TENS, UNITS
from .text import STOP, concept, content, tokens

DOMAINS = {"resume": resume.check, "keel": keel.check}
COVERAGE_NEEDED = 0.6
CHANGE_WORDS = {concept(w) for w in ["raise", "reduce", "halve", "double", "triple", "faster", "slower", "make"]}
NUMBER_WORDS = {concept(w) for w in [*SMALL, *TENS, *UNITS, "percent", "percentage", "point", "half", "time", "times"] if w.isalpha()}


class JudgeError(RuntimeError):
    """The model gave no usable answer. The case goes to review and counts as a failed prediction."""


Judge = Callable[[dict[str, Any], Record, list[Claim], set[str]], list[Claim]]


@dataclass(frozen=True)
class Options:
    """Switches for the ablation study. Everything is on in the real system."""
    rules: bool = True
    judge: bool = True
    quotes: bool = True
    whole_judge: bool = False   # earlier design, kept for comparison


def gate(record: Record) -> list[Claim]:
    """Reasons to stop before reading the claim at all."""
    known = [c for c in record.citations if c in record.evidence]
    if not record.citations:
        return [Claim("citations", INSUFFICIENT, "NO_CITATION", "Nothing is cited.", decided_by="rules/citations")]
    if len(known) != len(record.citations):
        return [Claim("citations", INSUFFICIENT, "UNKNOWN_CITATION", "A cited source does not exist.", decided_by="rules/citations")]
    if not any(record.facts[c].strip() for c in known):
        return [Claim("citations", INSUFFICIENT, "INSTRUCTION_IS_NOT_EVIDENCE", "The cited text is an instruction, not a fact.",
                      decided_by="rules/citations")]
    if all(c in record.job_ads for c in known):
        return [Claim("citations", INSUFFICIENT, "JOB_AD_IS_NOT_EVIDENCE",
                      "Only a job description is cited. It says what an employer wants, not what the applicant did.",
                      [Quote.take(record.evidence, known[0], 0, len(record.evidence[known[0]]))], decided_by="rules/citations")]
    return []


def residual(proposal: str, record: Record, claims: list[Claim]) -> tuple[list[tuple[int, int]], float]:
    """Phrases of the proposal whose words the cited sources do not contain, and the share of words that are covered.

    Numbers and units are left out because the typed checks own them.
    """
    known = set().union(*(content(body) for body in record.cited.values())) if record.cited else set()
    known |= NUMBER_WORDS
    if any(c.reason_code == "CALCULATION_AGREES" for c in claims):
        known |= CHANGE_WORDS
    said, spans, previous = 0, [], None
    for index, token in enumerate(tokens(proposal)):
        if token.low in STOP or token.text[0].isdigit():
            continue
        said += 1
        if concept(token.text) in known:
            continue
        if spans and previous == index - 1 and proposal[spans[-1][1]:token.start].isspace():
            spans[-1] = (spans[-1][0], token.end)
        else:
            spans.append((token.start, token.end))
        previous = index
    missing = sum(sum(t.low not in STOP for t in tokens(proposal[a:b])) for a, b in spans)
    return spans, 1 - missing / max(1, said)


def covered(proposal: str, record: Record, share: float) -> Claim:
    wanted = content(proposal)
    best = max(record.cited, key=lambda s: len(content(record.cited[s]) & wanted))
    return Claim(proposal, SUPPORTED, "WORDS_COVERED", f"{share:.0%} of the meaningful words appear in the cited source.",
                 [Quote.take(record.evidence, best, 0, len(record.evidence[best]))], 0, len(proposal), "rules/coverage")


def coverage(proposal: Any, record: Record, claims: list[Claim], unbound: set[str]) -> list[Claim]:
    """Used only when no judge is available: do the cited words account for the claim's words?"""
    if isinstance(proposal, dict):
        return [Claim(slot, INSUFFICIENT, "SLOT_NOT_CHECKED", "No rule could tie this to the request.", decided_by="rules/coverage")
                for slot in sorted(unbound)]
    spans, share = residual(proposal, record, claims)
    if share >= COVERAGE_NEEDED:
        return [covered(proposal, record, share)]
    return [Claim(proposal[a:b], INSUFFICIENT, "WORDING_NOT_COVERED", "These words are not in the cited source.", [], a, b, "rules/coverage")
            for a, b in spans]


def verify(case: dict[str, Any], judge: Judge | None = None, options: Options | None = None) -> Decision:
    options = options or Options()
    proposal, evidence = case["proposal"], case["evidence"]
    domain = case.get("domain", "resume")
    record = read(evidence, case.get("citations", []))
    warnings = [f"{source}: ignored an instruction inside the document: {evidence[source][a:b]!r}"
                for source, a, b in record.instructions]
    warnings += [f"{source}: treated as a job description, not as evidence" for source in sorted(record.job_ads)]
    warnings += [f"{old}: replaced by {new}" for old, new in record.superseded.items()]

    claims: list[Claim] = []
    error = None
    if options.rules:
        claims = gate(record)
        if not claims or claims[0].reason_code == "JOB_AD_IS_NOT_EVIDENCE":
            claims += DOMAINS[domain](proposal, record)
    settled = any(c.verdict != SUPPORTED for c in claims)
    unbound = _unbound(proposal, claims) if isinstance(proposal, dict) else set()
    if isinstance(proposal, dict) and claims and not settled and not unbound:
        pass  # Every slot is tied to the request. There is nothing left for a model to judge.
    elif (options.rules and not options.whole_judge and not settled and isinstance(proposal, str)
          and not residual(proposal, record, claims)[0]):
        claims.append(covered(proposal, record, 1.0))
    elif judge is not None and options.judge and not settled:
        try:
            judged = judge(case, record, claims, unbound)
            claims += [_audit(c, record, claims) if options.quotes else c for c in judged]
            if not judged:
                raise JudgeError("The judge returned no claims.")
        except JudgeError as problem:
            error = str(problem)
            claims.append(Claim("semantic check", INSUFFICIENT, "JUDGE_UNAVAILABLE", error, decided_by="judge"))
    elif not settled and options.rules:
        claims += coverage(proposal, record, claims, unbound)
    verdict = roll_up(claims)
    return Decision(verdict, claims, action_for(verdict), question=_question(claims) if verdict == INSUFFICIENT else None,
                    warnings=warnings, error=error)


def _unbound(proposal: dict[str, Any], claims: list[Claim]) -> set[str]:
    """Slots of a call that no rule has confirmed."""
    shown = {c.text.split(" = ")[0] for c in claims if c.verdict == SUPPORTED}
    needed = {proposal["tool"]} | (set(proposal.get("args", {})) - {"to"})
    return needed - shown


def _audit(claim: Claim, record: Record, checked: list[Claim]) -> Claim:
    """A quote must exist, and must come from text that is allowed to count, before its verdict does."""
    if claim.verdict == SUPPORTED and not claim.quotes:
        # The judge may lean on arithmetic that code has already tied to a quote.
        for other in checked:
            if other.verdict == SUPPORTED and other.quotes and 0 <= other.start < claim.end and claim.start < other.end:
                claim.quotes = list(other.quotes)
                break
    genuine = [q for q in claim.quotes if q.is_genuine(record.evidence)]
    usable = [q for q in genuine if record.facts[q.source][q.start:q.end].strip() and q.source not in record.job_ads]
    cited = [q for q in usable if q.source in record.citations]
    if claim.verdict == SUPPORTED and not cited:
        code = "QUOTE_NOT_FOUND" if not genuine else "CITATION_DOES_NOT_COVER"
        why = "The judge approved this without a genuine quote from a cited source."
        return Claim(claim.text, INSUFFICIENT, code, why, usable, claim.start, claim.end, claim.decided_by + "+quote-audit")
    if claim.verdict == CONTRADICTED and not usable:
        return Claim(claim.text, INSUFFICIENT, "QUOTE_NOT_FOUND", "The judge saw a contradiction but quoted nothing genuine.",
                     [], claim.start, claim.end, claim.decided_by + "+quote-audit")
    claim.quotes = usable
    return claim


QUESTIONS = {
    "OWNERSHIP_NOT_ESTABLISHED": "What was your own role in this work, and who else was involved?",
    "ASSET_AMBIGUOUS": "Which asset do you mean?",
    "PARAMETER_AMBIGUOUS": "Which measurement do you mean?",
    "WINDOW_NOT_ESTABLISHED": "What start and end time should be used?",
    "WINDOW_NOT_STATED": "What time window should be used?",
    "SOURCES_DISAGREE": "The sources disagree. Which one is correct?",
    "SKILL_TENURE_NOT_ESTABLISHED": "How many months of that work used this skill?",
    "SETTING_CHANGED": "Have you used this professionally? If so, where?",
    "UNSUPPORTED_QUANTITY": "Where does this number come from?",
    "CHANGE_NOT_ESTABLISHED": "What was the value before the change, measured the same way?",
    "AWARD_NOT_ESTABLISHED": "Did this win an award? If so, which one?",
    "NOT_IN_PRODUCTION": "Was this released to real users?",
    "NOT_MERGED": "Has the contribution been merged?",
    "CAUSE_NOT_ESTABLISHED": "What shows that one caused the other?",
    "TARGET_STATED_AS_RESULT": "Was this result ever measured?",
    "CITATION_DOES_NOT_COVER": "Should the citation point to a different source?",
    "JOB_AD_IS_NOT_EVIDENCE": "Do you have this skill? Where did you use it?",
}


def _question(claims: list[Claim]) -> str:
    for claim in claims:
        if claim.verdict == INSUFFICIENT and claim.reason_code in QUESTIONS:
            return QUESTIONS[claim.reason_code]
    return "What evidence supports this statement?"
