"""One proposal in, one decision out.

1. Text that cannot count as evidence is set aside.
2. Typed checks look for one kind of distortion each. A check that did the sums can refute. A check that matched wording
   can only doubt. A link that the line makes between two facts, and the record plainly does not, goes back to the person.
   None of them can approve: finding nothing wrong is not the same as finding proof.
3. A grounding model reads the whole claim against the record. It cannot overrule a refutation, and its approval only
   counts when the sentences it relied on really are in a cited source.
4. An approval faces one more question: does the line say more than the record does? "Led" for "took part in" follows
   closely enough to pass the first reading, and it is the kind of mistake that costs an applicant the job.
5. An approval that would go over a doubt has to answer it. The doubt is put to the model in the words of the check, or
   as a statement of its own when it is about such a link or about who did one part. The line passes only if the record settles it.
   Before a line with "more than" or "under" is refused, it is read again with the recorded figure in place of the limit.
   Code has compared the two, and models are bad at it.
6. Notes often describe a thing without saying who made it. If the model objects to such a line, it is asked again with
   "someone" as the subject. That the applicant did it is then written down as an assumption anyone can see.
7. A line that passed all this and makes several claims is read once more, claim by claim. Read as a whole, three true
   claims can carry a false one through.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from typing import Any, Protocol

from .domains import amounts, keel, resume
from .domains.parts import Part, parts
from .evidence import Record, read
from .facts import Fact, compare, work_out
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
from .quantity import read_once

DOMAINS = {"resume": resume.check, "keel": keel.check, "general": amounts.check}      # "general" is a statement about anything, with nobody it speaks for


class JudgeError(RuntimeError):
    """The model gave no usable answer. The case goes to review and counts as a failed prediction."""


@dataclass
class Reading:
    """What the grounding model said about one claim."""
    supported: bool
    why: str
    quotes: list[Quote] = field(default_factory=list)   # sentences it really copied, located in the sources
    start: int = -1                                     # the words it disputes
    end: int = -1
    conflict: bool = False                              # the record rules the claim out, rather than staying silent
    nearest: list[Quote] = field(default_factory=list)  # the closest passage, when it copied none: shown with a refusal, never with an approval


class Judge(Protocol):
    def read(self, case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool = False) -> Reading:
        """Does the claim follow from the record? With `anybody`, did it happen at all, whoever did it?"""
        ...

    def overstates(self, case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool = False) -> Reading:
        """Does the claim say more than the record? `supported` is True when it does not."""
        ...

    def settles(self, case: dict[str, Any], record: Record, notes: list[Fact], objection: str) -> Reading:
        """Does the record settle this objection to the claim? `supported` is True when it does."""
        ...

    def slots(self, case: dict[str, Any], record: Record, unbound: set[str]) -> list[Claim]: ...


@dataclass(frozen=True)
class Options:
    """Switches for the ablation study. Everything is on in the real system."""
    rules: bool = True
    notes: bool = True              # arithmetic worked out by code and shown to the model
    second_look: bool = True        # the question about overstatement
    objections: bool = True         # a doubt is put to the model before an approval goes over it
    parts: bool = True              # an approved line with several claims in it is read once more, claim by claim
    silence_approves: bool = False  # without a model: what happens if "no objection" is mistaken for proof
    doubts_decide: bool = False     # without a model: take every doubt as the final word


def gate(record: Record) -> list[Claim]:
    """Reasons to stop before reading the claim at all."""
    def stop(code: str, why: str, quotes: list[Quote] | None = None) -> list[Claim]:
        return [Claim("citations", INSUFFICIENT, code, why, quotes or [], decided_by="rules/citations")]

    known = [c for c in record.citations if c in record.evidence]
    if not record.citations:
        return stop("NO_CITATION", "Nothing is cited.")
    if len(known) != len(record.citations):
        return stop("UNKNOWN_CITATION", "A cited source does not exist.")
    if not any(record.evidence[c].strip() for c in known):
        return stop("EMPTY_SOURCE", "The cited source is empty.")
    if not any(record.facts[c].strip() for c in known):
        return stop("INSTRUCTION_IS_NOT_EVIDENCE", "The cited text is an instruction, not a fact.")
    if all(c in record.job_ads for c in known):
        return stop("JOB_AD_IS_NOT_EVIDENCE", "Only a job description is cited. It says what an employer wants, not what the applicant did.",
                    [Quote.take(record.evidence, known[0], 0, len(record.evidence[known[0]]))])
    return []


@read_once()
def verify(case: dict[str, Any], judge: Judge | None = None, options: Options | None = None) -> Decision:
    options, domain = options or Options(), case.get("domain", "resume")
    proposal, evidence = case["proposal"], case["evidence"]
    record = read(evidence, case.get("citations", []))
    notes: list[Fact] = []
    if options.notes and isinstance(proposal, str):
        notes = list({n.text: n for n in work_out(record.cited) + compare(proposal, record.cited)}.values())
    warnings = [f"{source}: ignored an instruction inside the document: {evidence[source][a:b]!r}" for source, a, b in record.instructions]
    warnings += [f"{source}: treated as a job description, not as evidence" for source in sorted(record.job_ads)]
    warnings += [f"{source}: a letter{f' about {name}' if name else ''}, taken to be about the applicant" for source, name in record.letters.items() if domain == "resume"]
    warnings += [f"{old}: replaced by {new}" for old, new in record.superseded.items()]
    warnings += [f"{old}: {evidence[old][a:b]!r} was corrected by {new}" for old, a, b, new in record.outdated]

    claims, error = gate(record), None
    if isinstance(proposal, dict) and domain != "keel" or not proposal:
        claims.append(Claim("proposal", INSUFFICIENT, "NOTHING_TO_CHECK", "There is no statement here to check.", decided_by="rules/proposal"))
    elif options.rules and (not claims or claims[0].reason_code == "JOB_AD_IS_NOT_EVIDENCE"):
        claims += DOMAINS[domain](proposal, record)
        notes += [Fact(c.explanation, q.source, q.start, q.end) for c in claims if c.reason_code == "PRODUCT_OF_THIS_KIND" for q in c.quotes] if options.notes else []
    settled = [c for c in claims if c.verdict != SUPPORTED and c.firm]
    if not settled:
        try:
            if isinstance(proposal, dict):
                claims += _call(case, record, claims, judge)
            elif judge is None:
                claims = _unread(proposal, claims, options)
            else:
                claims = _claims(case, record, _text(case, record, claims, notes, judge, options), judge, options)
        except JudgeError as problem:
            error = str(problem)
            claims.append(Claim("semantic check", INSUFFICIENT, "JUDGE_UNAVAILABLE", error, decided_by="model"))
    verdict = roll_up(settled or claims)   # a doubt beside a settled finding is shown, and does not count
    claims.sort(key=lambda c: c.verdict == SUPPORTED or not c.firm)
    return Decision(verdict, claims, action_for(verdict), question=_question(claims) if verdict == INSUFFICIENT else None,
                    warnings=warnings, notes=[n.text for n in notes], error=error)


def _call(case: dict[str, Any], record: Record, claims: list[Claim], judge: Judge | None) -> list[Claim]:
    """Every slot of a tool call has to be tied to the request. A model only reads the ones no rule could tie."""
    args = case["proposal"].get("args")
    unbound = {str(case["proposal"].get("tool", "")), *(args if isinstance(args, dict) else {})} - keel.covered(claims)
    if not unbound:
        return []
    if judge is None:
        return [Claim(slot, INSUFFICIENT, "SLOT_NOT_CHECKED", "No rule could tie this to the request.", decided_by="rules/coverage")
                for slot in sorted(unbound)]
    return judge.slots(case, record, unbound)


def _unread(proposal: str, claims: list[Claim], options: Options) -> list[Claim]:
    """Without a model nothing is approved, and a doubt stays a doubt."""
    doubts = [c for c in claims if c.verdict != SUPPORTED]
    if doubts:
        return claims if options.doubts_decide else [c if c.verdict == SUPPORTED else replace(c, verdict=INSUFFICIENT) for c in claims]
    verdict, why = (SUPPORTED, "No typed check objects.") if options.silence_approves else (
        INSUFFICIENT, "No typed check objects, but nothing has confirmed the claim either.")
    return [*claims, Claim(proposal, verdict, "NO_OBJECTION", why, [], 0, len(proposal), "rules")]


def _claims(case: dict[str, Any], record: Record, found: list[Claim], judge: Judge, options: Options) -> list[Claim]:
    """Every claim in an approved line has to hold by itself too. Read as a whole, three true claims can carry a false one through."""
    line, each = case["proposal"], []
    if options.parts and case.get("domain", "resume") == "resume" and roll_up(found) == SUPPORTED:
        each = parts(line, " ".join(record.trusted.values()))
    for part in each if len(each) > 1 else ():
        own = resume.check(part.text, record) if options.rules else []
        notes = list({n.text: n for n in work_out(record.cited) + compare(part.text, record.cited)}.values()) if options.notes else []
        if not any(c.firm for c in own if c.verdict != SUPPORTED):
            words = line[part.start:part.end]
            unsigned = resume.author_unnamed(words[:1].upper() + words[1:], record) or resume.done_by_the_writer(words, record)
            own = _text({**case, "proposal": part.text}, record, own, notes, judge, replace(options, second_look=False), unsigned)
        found = [*found, *(_placed(c, line, part) for c in own if c.verdict != SUPPORTED or c.decided_by.startswith("model"))]       # the numbers were settled for the whole line
    return found


def _placed(claim: Claim, line: str, part: Part) -> Claim:
    """A finding about one claim, with its words where they stand in the line."""
    at = line.lower().find(claim.text.lower(), part.start, part.end) if claim.text else -1
    start, end = (at, at + len(claim.text)) if at >= 0 else (part.start, part.end)
    return replace(claim, text=line[start:end], start=start, end=end)


def _text(case: dict[str, Any], record: Record, claims: list[Claim], notes: list[Fact], judge: Judge, options: Options, unsigned: bool | None = None) -> list[Claim]:
    proposal, doubts, exact = case["proposal"], [c for c in claims if c.verdict != SUPPORTED], None
    whole, personal = (0, len(proposal)), case.get("domain", "resume") == "resume"

    def refuse(reading: Reading, code: str, by: str) -> list[Claim]:
        # A typed check knows what kind of problem it found, unless all it says is that no source gives a number. That is a gap or a conflict.
        # Without a check that knows, the model's explanation is searched for the kind.
        views = [c for c in doubts if c.reason_code != "UNSUPPORTED_QUANTITY"]
        conflict = any(c.verdict == CONTRADICTED for c in views) if views else reading.conflict
        start, end = (reading.start, reading.end) if reading.start >= 0 and not exact else whole
        return [*claims, Claim(proposal[start:end], CONTRADICTED if conflict else INSUFFICIENT, code or ("CONFLICTS_WITH_RECORD" if conflict else "NOT_IN_RECORD"),
                               reading.why, reading.quotes or reading.nearest, start, end, by)]

    reading, assumed = judge.read(case, record, notes), False
    unsigned = personal and not doubts and (resume.author_unnamed(proposal, record) if unsigned is None else unsigned)
    compared = amounts.with_figures(proposal, record) if options.rules and not reading.supported else None
    with_figure = {**case, "proposal": compared or proposal}
    if compared:
        again = judge.read(with_figure, record, notes)
        objected = re.search(rf"(?<!\w){re.escape(compared[again.start:again.end])}(?!\w)", proposal) if again.start >= 0 else None
        if again.supported:
            reading, exact, case = again, compared, with_figure         # the questions that follow are about the same sentence
        elif objected:      # It objects to words that the line has too. The first answer may only have got the comparison wrong.
            reading = replace(again, start=objected.start(), end=objected.end())
    if unsigned and not reading.supported:
        event = judge.read(with_figure, record, notes, anybody=True)
        if event.supported:
            reading, assumed, exact, case = event, True, compared, with_figure
    if not reading.supported:
        return refuse(reading, "", "model/grounding")
    genuine = [q for q in reading.quotes if q.is_genuine(record.evidence) and q.source in record.cited and record.facts[q.source][q.start:q.end].strip()]
    if not genuine:
        return [*claims, Claim(proposal, INSUFFICIENT, "QUOTE_NOT_FOUND", "The model approved this without copying a sentence from a cited source.",
                               [], *whole, "model/grounding+quote-audit")]
    if options.second_look and personal:
        look = judge.overstates(case, record, notes, anybody=assumed)
        if unsigned and not assumed and not look.supported:
            look = judge.overstates(case, record, notes, anybody=True)
            assumed = look.supported
        if not look.supported:
            return refuse(look, "OVERSTATED", "model/overstatement")
    kept, resolved = [c for c in claims if c.verdict == SUPPORTED], []
    if doubts and options.objections:
        # A doubt about a link between two facts, or about who did one part, is asked as a statement that has to follow from the record. The other doubts are asked together.
        told = {statement: c.explanation for c in doubts if (statement := resume.statement(c, proposal))}
        objection = " ".join(dict.fromkeys(c.explanation for c in doubts if c.explanation not in told.values()))
        for statement, why in [*told.items(), *([("", objection)] if objection else [])]:
            reply = judge.read({**case, "proposal": statement}, record, notes) if statement else judge.settles(case, record, notes, why)
            if not reply.supported:
                return refuse(replace(reply, start=-1, end=-1) if statement else reply, "OBJECTION_HOLDS", "model/objection")
            resolved.append(Claim(proposal, SUPPORTED, "OBJECTION_SETTLED", f"A check objected: {why} The model replied: {reply.why}", [], *whole, "model/objection"))
    author = [Claim(proposal, SUPPORTED, "AUTHOR_ASSUMED", "The record does not say who did this. These are the applicant's own notes, so it is taken to be them.", [], *whole, "rules/authorship")]
    figure = [Claim(proposal, SUPPORTED, "LIMIT_COMPARED", f"Code compared the figures, and the model read the claim with the recorded one: “{exact}”", [], *whole, "rules/figures")]
    return [*kept, *(author if assumed else []), *(figure if exact else []), *resolved, Claim(proposal, SUPPORTED, "GROUNDED", reading.why, genuine, *whole, "model/grounding")]


QUESTIONS = {
    "OWNERSHIP_NOT_ESTABLISHED": "What was your own role in this work, and who else was involved?",
    "ROLE_BELONGS_TO_ANOTHER": "What was your own part in this work?",
    "OVERSTATED": "What exactly was your part, and how far did it get?",
    "OVERLAP_NOT_RECORDED": "Did these two really happen at the same time?",
    "TOOL_NOT_LINKED": "What did you make this with?",
    "TITLE_NOT_RECORDED": "What was your job title?",
    "ASSET_AMBIGUOUS": "Which asset do you mean?",
    "PARAMETER_AMBIGUOUS": "Which measurement do you mean?",
    "WINDOW_NOT_ESTABLISHED": "What start and end time should be used?",
    "WINDOW_NOT_STATED": "What time window should be used?",
    "SOURCES_DISAGREE": "The sources disagree. Which one is correct?",
    "SKILL_TENURE_NOT_ESTABLISHED": "How many months of that work used this skill?",
    "SETTING_CHANGED": "Have you used this professionally? If so, where?",
    "UNSUPPORTED_QUANTITY": "Where does this number come from?",
    "PERIODS_ADDED_UP": "Do all of these periods count towards it?",
    "CHANGE_NOT_ESTABLISHED": "What was the value before the change, measured the same way?",
    "AWARD_NOT_ESTABLISHED": "Did this win an award? If so, which one?",
    "NOT_IN_PRODUCTION": "Was this released to real users?",
    "NOT_MERGED": "Has the contribution been merged?",
    "CAUSE_NOT_ESTABLISHED": "What shows that one caused the other?",
    "TARGET_STATED_AS_RESULT": "Was this result ever measured?",
    "ONLY_PROPOSED": "Was this ever put into practice?",
    "CITATION_DOES_NOT_COVER": "Should the citation point to a different source?",
    "JOB_AD_IS_NOT_EVIDENCE": "Do you have this skill? Where did you use it?",
    "EMPTY_SOURCE": "The cited source has no text. Did the right document get attached?",
}


def _question(claims: list[Claim]) -> str:
    """The most specific open point. What a check found beats a general remark about the wording."""
    codes = [c.reason_code for c in claims if c.verdict != SUPPORTED and c.reason_code in QUESTIONS]
    return QUESTIONS[next((c for c in codes if c != "OVERSTATED"), codes[0])] if codes else "What record shows this?"
