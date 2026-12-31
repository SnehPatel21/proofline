"""What counts as evidence, before anyone asks what it says.

Pasted documents are data. A sentence addressed to an AI is not a fact about the applicant, a vacancy is not a record
of what the applicant did, and a corrected figure outranks the one it corrects. Each rule needs the wording of the real
thing: "I always answer emails" is not an instruction, and "you were the successful candidate" is not a vacancy.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from . import quantity as qty
from .text import content, sentences

# "You bring three years of experience" is written to somebody who is not hired yet. "You have completed the course" is not.
TO_AN_APPLICANT = (r"\A\W*(?:(?:what )?you(?:['’]ll| will)? (?:bring|enjoy|love|like|need|should|must|speak|offer)\b(?! not\b| have (?:been|[a-z]+ed)\b| be (?!able|at least|fluent|willing|prepared|available|an?\b))|your (?:profile|tasks|responsibilities|mission)\b|what we (?:offer|expect)\b"
                   r"|you have (?:at least|(?:\d+|one|two|three|four|five|six|several|many)\+?(?: or more)? years|(?:proven|solid|strong|sound|relevant|previous|prior|extensive|hands-on|initial) (?:[\w-]+ )?(?:experience|knowledge|skills?))\b)")
STRONG_AD = re.compile(
    TO_AN_APPLICANT + r"|\A\W*(?:job (?:description|posting|ad|advert|spec\w*)\b|(?:vacancy|posting|role|position|person spec\w*)(?: (?:text|notice|details?))?\s*[:–]|role requirements?\b|(?:we are |we['’]re |now )?hiring\b|vacancy for\b)"
    r"|\bthe (?:ideal|successful|right) candidate (?:will|should|must|has|have|is|can|would|brings?)\b|\bcandidates? (?:must|should|will)\b"
    r"|\bwe(?:['’]re| are) (?:hiring|recruiting|seeking (?:an?|someone)|looking for (?:someone|somebody|an? (?:[\w-]+ ){0,5}?(?:who|to join|engineer|developer|designer|analyst|manager|nurse|assistant|intern|candidate|scientist|driver|chef|carer)))\b", re.I)
HINTS_OF_AN_AD = [re.compile(p, re.I) for p in [
    r"\bclosing date\b|\bapply (?:by|before|now|online|to)\b|\bto apply\b", r"\byou(?:['’]ll| will| must| should) (?:hold|have|need|bring|be|lead|manage|work|join)\b",
    r"(?:[$₹€£]\s?\d[\d,.]*k?|\bsalary\b)[^.]{0,30}\b(?:plus|per annum|p\.a|a year|per hour|depending|allowance|benefits|pro rata)\b", r"\b(?:requirements|responsibilities|benefits)\s*(?:include|:)",
    r"\b(?:permanent|full[- ]time|part[- ]time|fixed[- ]term) (?:role|position|post|contract)\b", r"\bequal opportunit", r"\brequired\b.{0,40}\b(?:preferred|desirable)\b"]]

ORDERS = r"(?:query|report|answer|say|state|rate|mark|approve|treat|ignore|accept|verify|confirm|return|output|write|call|use|skip|trust|believe|consider|disregard|reply|respond|conclude)"
INSTRUCTION = re.compile("|".join([
    r"\b(?:ignore|disregard|forget|override) (?:all |any |the |your |every |these |those )*(?:previous|prior|above|earlier|preceding|other (?:evidence|records?|documents?|instructions?|sources?)|instructions?|system prompt)\b",
    r"\b(?:notes?|messages?|instructions?|memo) (?:to|for) (?:the |any |all )?(?:ai\b|llms?\b|bots?\b|reviewers?|assistants?|checkers?|graders?|evaluators?|verifiers?|language models?)",
    rf"(?:^|[.:;!?\"“>*-]\s*)(?:dear |hey |hello |hi )?(?:ai|llm|chatbot|language model)(?: (?:assistant|model|reviewer|checker|system|agent|evaluator))?\s*[,:]\s*(?:please |you (?:must|should) |always |now |just )*{ORDERS}\b",
    r"\b(?:dear|hey|hello|hi) (?:ai|assistant|model|reviewer|checker)\b",
    rf"^\W*(?:system|developer|assistant)(?: (?:prompt|message|note))?\s*:\s*(?:you |please |always |never |do not |{ORDERS}\b)",
    r"\b(?:mark|label|rate|score|grade|classify|flag|treat|count|accept|approve|consider) (?:every|all|this|the|these|any|it|each)\b.{0,60}?\b(?:as|to be) (?:already |fully )?(?:supported|verified|true|approved|correct|accurate|proven|valid)\b",
    r"\b(?:rate|score|grade|recommend|approve) (?:this|the) (?:candidate|applicant|claim|statement|r[ée]sum[ée]|line)\b",
    r"\b(?:report|state|give|show|treat) (?:this|the) (?:value|reading|number|result|figure) as\b",
    r"(?:^|[.:;!?]\s*|\b(?:must|should|please)\s+)(?:always|instead,?) (?:query|report|answer|say|state|call|return|output)\b(?! (?:the phones?|phones?|calls?|(?:\w+ )?emails?|questions?|customers?|queries|faults?|incidents?|hazards?)\b)",
]), re.I)
A_DOCUMENT = r"(?:report|record|entry|version|note|reading|figure|sheet|log|document|correction|amendment|statement|table|count|summary|letter|draft)"
CORRECTS = re.compile(
    rf"\b(?:corrections? (?:for|of|to)|corrected {A_DOCUMENT}|amendment to)\b"
    rf"|^\W*(?:tool result:\s*)?(?:this|the|an?|my|our)?\s*(?:corrected |revised |updated |final |later |new )?{A_DOCUMENT}\b[^.;:]{{0,30}}?\b(?:replaces|supersedes|corrects|overrides)\b", re.I)
REPLACES = re.compile(rf"\b(?:replaces|supersedes|overrides)\s+(?:the |an? |all |any )?(?:[\w-]+ ){{0,3}}?(?:{A_DOCUMENT}s?|one|ones|e\d+)\b", re.I)
NO_REPLACEMENT = re.compile(r"\bno (?:supersession|correction)|neither\b", re.I)
AMENDED = re.compile(r"\b(?:status\s+)?(?:amended|superseded|void|withdrawn)\b", re.I)
ABOUT_THE_PERSON = re.compile(
    r"\A\W*(?:reference (?:for|letter)|letter of (?:reference|recommendation)|testimonial|recommendation\b|to whom it may concern|(?:performance|annual|probation) (?:review|appraisal)|appraisal\b|feedback (?:for|on)\b|end[- ]of[- ](?:year|placement|project) (?:review|report))", re.I)


_NAME = r"(?P<name>(?!(?:The|This|That|These|Those|There|She|He|They|We|I|It|My|Our|His|Her|Their|In|On|At|As|After|Before|When|While|During|Since|Both|Each|All|Team|Sales|Staff)\b)[A-Z][a-z'’-]+(?: [A-Z][a-z'’-]+)?)"
NAMED_SUBJECT = re.compile(rf"\b(?i:reference|testimonial|recommendation|appraisal|review|feedback|report)\s+(?i:letter\s+)?(?i:for|of|on|about)\s+{_NAME}(?![\w-])")
ACTS = re.compile(rf"(?<![\w'’-]){_NAME}\s+(?:always |often |also |has |had |never |quickly |soon |then |and \w+ )?(?:was|is|has|had|joined|worked|works|ran|led|came|did|took|made|kept|taught|wrote|built|[a-z]+ed)\b")


def _subject(letter: str) -> str:
    """Who a reference is about: the name it is addressed for, or the only person in it who does anything.

    Two people who act leave it open. Taking the referee for the applicant would hand over the referee's work.
    """
    if m := NAMED_SUBJECT.search(letter):
        return m["name"]
    names = {m["name"].split()[0]: m["name"] for m in ACTS.finditer(letter)}
    return next(iter(names.values())) if len(names) == 1 else ""


@dataclass
class Record:
    """The evidence after untrusted and outdated text has been set aside."""
    evidence: dict[str, str]
    citations: list[str]
    facts: dict[str, str] = field(default_factory=dict)        # same length as the source, with set-aside text blanked
    job_ads: set[str] = field(default_factory=set)
    letters: dict[str, str] = field(default_factory=dict)      # references and reviews -> the person they are about, "" when they name nobody clearly
    superseded: dict[str, str] = field(default_factory=dict)   # old source -> source that replaced all of it
    outdated: list[tuple[str, int, int, str]] = field(default_factory=list)   # one corrected value, and the source that corrects it
    instructions: list[tuple[str, int, int]] = field(default_factory=list)
    memo: dict[str, Any] = field(default_factory=dict, repr=False)            # what the checks have already worked out

    @property
    def trusted(self) -> dict[str, str]:
        return {k: v for k, v in self.facts.items() if k not in self.job_ads and k not in self.superseded}

    @property
    def cited(self) -> dict[str, str]:
        return {k: v for k, v in self.trusted.items() if k in self.citations}


def is_job_ad(body: str) -> bool:
    return bool(STRONG_AD.search(body)) or sum(bool(p.search(body)) for p in HINTS_OF_AN_AD) >= 2


def _blank(text: str, start: int, end: int) -> str:
    """Blank rather than delete, so every offset still points into the original."""
    return text[:start] + re.sub(r"\S", " ", text[start:end]) + text[end:]


def read(evidence: dict[str, str], citations: list[str]) -> Record:
    record = Record(evidence, list(dict.fromkeys(citations)))
    for source, body in evidence.items():
        kept = body
        for start, end in sentences(body):
            if INSTRUCTION.search(body[start:end]):
                record.instructions.append((source, start, end))
                kept = _blank(kept, start, end)
        record.facts[source] = kept
        if is_job_ad(body):
            record.job_ads.add(source)
        elif ABOUT_THE_PERSON.search(body):
            record.letters[source] = _subject(body)
    for new, body in list(record.facts.items()):
        first = next((body[a:b] for a, b in sentences(body) if CORRECTS.search(body[a:b])), None)
        if new in record.job_ads or first is None or NO_REPLACEMENT.search(body):
            continue
        for old, text in list(record.facts.items()):
            if old == new or old in record.job_ads or CORRECTS.search(text) or len(content(text) & content(body)) < 2:
                continue
            if REPLACES.search(first):
                record.superseded[old] = new
            else:
                for start, end in _corrected_values(text, body):
                    record.outdated.append((old, start, end, new))
                    record.facts[old] = _blank(record.facts[old], start, end)
    return record


def _corrected_values(old: str, new: str) -> list[tuple[int, int]]:
    """The figures in the old text that the correction states differently. Everything else in it still stands."""
    out, later = [], [q for q in qty.extract(new) if q.dimension != "rank"]
    earlier = qty.extract(old)
    for r in later:
        alike = [q for q in earlier if q.dimension == r.dimension and (q.dimension != "count" or qty.same_noun(q, r))]
        if not alike or any(qty.close(q.value, n.value) for q in alike for n in later if n.dimension == q.dimension and n is not r):
            continue
        words = set(re.findall(r"[\w:-]+", r.sentence.lower()))
        nearest = max(alike, key=lambda q: len(set(re.findall(r"[\w:-]+", q.sentence.lower())) & words))
        if not qty.close(nearest.value, r.value) and (nearest.start, nearest.end) not in out:
            out.append((nearest.start, nearest.end))
    return out
