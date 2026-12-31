"""The reading step: a model trained for one question, "does this text follow from these documents?"

IBM's Granite Guardian (8B, Apache 2.0) gets the whole claim, the cited sources and the arithmetic notes. It writes
down the sentences that matter, its reasons and the words it disputes. Nothing it writes is taken on trust: quotes are
looked up in the sources and disputed words are looked up in the claim.
"""
from __future__ import annotations

import json
import re
from dataclasses import replace
from typing import Any

from .domains import keel, resume
from .domains.keel_tools import ASSET, catalog
from .engine import JudgeError, Reading
from .evidence import Record
from .facts import Fact
from .llm import ModelError, Models, Reply, Session, prompt
from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from .text import content, sentences

NOTES = "arithmetic worked out from the records"
# How sure a short answer has to be before a follow-up passes on it. Every other one is asked again in full, so no short answer ever refuses a line.
# Both bars were set on the used sets, where the full answer never objected above them: 0 of 174 single claims, 0 of 17 doubts, and 0 of 222
# questions about overstatement. That question is not the one the model was trained for, and its short answer is sure too easily.
SURE, SURE_IT_ADDS_NOTHING = 0.99, 0.999
PARTS = re.compile(r"Relevant_sentences:(?P<sentences>.*?)Rationale:(?P<why>.*?)(?:Claim_error_span:(?P<span>.*?))?(?:Since there is|$)", re.S)
QUOTED = re.compile(r"[\"\u201c]([^\"\u201c\u201d]+)[\"\u201d]|(?<!\w)'([^']+)'(?!\w)")
SCORE = re.compile(r"<score>\s*(yes|no)\s*</score>", re.I)
MARKUP = re.compile(r"<(?=[A-Za-z/|!])|(?<=[A-Za-z/|\"'])>")


def defused(text: str) -> str:
    """A document can contain "<score> no </score>". The model copies what it reads, so its own markup is taken out first, one character for another."""
    return MARKUP.sub(lambda m: "(" if m.group() == "<" else ")", text)


def slots_schema(options: dict[str, list[str]]) -> dict[str, Any]:
    return {"type": "object", "required": ["slots"], "additionalProperties": False, "properties": {"slots": {
        "type": "object", "required": list(options), "additionalProperties": False, "properties": {
            slot: {"type": "object", "required": ["quote", "choice"], "additionalProperties": False, "properties": {
                "quote": {"type": "string"}, "choice": {"type": "string", "enum": [*values, "unclear"]}}}
            for slot, values in options.items()}}}}


READER_SCHEMA = {"type": "object", "required": ["relevant_sentences", "rationale", "disputed_words", "follows"], "additionalProperties": False,
                 "properties": {"relevant_sentences": {"type": "string"}, "rationale": {"type": "string"}, "disputed_words": {"type": "string"},
                                "follows": {"type": "boolean"}}}


class GroundingJudge:
    """Keeps its replies so a run can store the raw output. With `general`, the chat model does the reading instead."""

    def __init__(self, models: Models, seed: int = 1, general: bool = False) -> None:
        self.models, self.seed, self.general = models, seed, general
        self.replies: list[Reply] = []

    def _complete(self, session: Session, system: str, user: str, schema: dict[str, Any] | None = None) -> str:
        try:
            self.replies.append(replace(session.complete(system, user, schema, self.seed), brief=session is self.models.brief))
        except ModelError as error:
            raise JudgeError(str(error)) from error
        return self.replies[-1].text

    def _json(self, system: str, user: str, schema: dict[str, Any]) -> dict[str, Any]:
        text = self._complete(self.models.chat, system, user, schema)
        try:
            data = json.loads(text)
        except json.JSONDecodeError as error:
            raise JudgeError(f"Unparseable model output: {error}") from error
        if not isinstance(data, dict):
            raise JudgeError("Model output is not an object")
        return data

    def read(self, case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool = False) -> Reading:
        return self._ask("groundedness", self._shown(case, record, notes, anybody), case, record, notes)

    def sure(self, case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool = False) -> Reading | None:
        return self._short("groundedness", self._shown(case, record, notes, anybody), SURE)

    def overstates(self, case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool = False) -> Reading:
        criterion, shown = prompt("overstates-v1").strip(), self._shown(case, record, notes, anybody)
        return self._short(criterion, shown, SURE_IT_ADDS_NOTHING) or self._ask(criterion, shown, case, record, notes)

    def settles(self, case: dict[str, Any], record: Record, notes: list[Fact], objection: str) -> Reading:
        criterion, shown = prompt("objection-v1").strip().replace("{objection}", defused(objection)), self._shown(case, record, notes, False)
        return self._short(criterion, shown, SURE) or self._ask(criterion, shown, case, record, notes, "reader-objection-v1")

    def score(self, case: dict[str, Any], record: Record) -> float:
        """The score without the reasons, and nothing else: how likely the model finds it that the claim follows."""
        return self._score("groundedness", self._shown(case, record, [], False))

    def _score(self, criterion: str, shown: dict[str, Any]) -> float:
        return json.loads(self._complete(self.models.brief, criterion, json.dumps(shown, ensure_ascii=False)))["fine"]

    def _short(self, criterion: str, shown: dict[str, Any], bar: float) -> Reading | None:
        """A follow-up asked for its score alone. It only counts when it is a sure "nothing to object". After anything else, a failure too, the question is asked in full."""
        if self.models.brief is None or self.general:
            return None
        try:
            fine = self._score(criterion, shown)
        except JudgeError:
            return None
        return Reading(True, f"Nothing to object, {int(fine * 1000) / 10}% sure.", sure=fine) if fine >= bar else None

    @staticmethod
    def _shown(case: dict[str, Any], record: Record, notes: list[Fact], anybody: bool) -> dict[str, Any]:
        """What the model gets to see: the cited sources, the arithmetic, and the claim as a sentence with a subject."""
        personal, claim = case.get("domain", "resume") == "resume", case["proposal"]
        documents = {"about the records": prompt("records-v2").strip()} if personal and not anybody else {}
        letters = {source: name for source, name in record.letters.items() if source in record.cited} if personal else {}
        if letters:
            named = "".join(f' In {source}, {name} is the applicant, so "I" in the text means {name}.' for source, name in letters.items() if name)
            documents["about the letters"] = f"A reference, review or appraisal in these records is about the applicant. The person it praises or describes is the applicant.{named}"
        documents |= {source: defused(body.strip()) for source, body in record.cited.items() if body.strip()}
        if notes:
            documents[NOTES] = " ".join(n.text for n in notes)
        return {"documents": documents, "text": defused(resume.with_subject(claim, "Someone" if anybody else "I", " ".join(record.trusted.values())) if personal else claim)}

    def _ask(self, criterion: str, shown: dict[str, Any], case: dict[str, Any], record: Record, notes: list[Fact], steps: str = "reader-overstates-v1") -> Reading:
        """`steps` tells the chat model how to work through a criterion. The grounding model was trained to."""
        if self.general:
            documents = "\n\n".join(f"[{name}]\n{body}" for name, body in shown["documents"].items())
            task = prompt("reader-v1") if criterion == "groundedness" else f"{criterion}\n\n{prompt(steps)}"
            data = self._json(task, f"DOCUMENTS\n{documents}\n\nTEXT\n{shown['text']}", READER_SCHEMA)
            text = (f"Relevant_sentences: {data.get('relevant_sentences', '')}\nRationale: {data.get('rationale', '')}\n"
                    f"Claim_error_span: {data.get('disputed_words', '')}\nSince there is\n<score> {'no' if data.get('follows') is True else 'yes'} </score>")
        else:
            text = self._complete(self.models.grounding, criterion, json.dumps(shown, ensure_ascii=False))
        return self._parse(text, case["proposal"], record, notes)

    def _parse(self, text: str, claim: str, record: Record, notes: list[Fact]) -> Reading:
        scores, parts = SCORE.findall(text), PARTS.search(text)
        if not scores:
            raise JudgeError(f"The model gave no score: {text[-200:]!r}")
        if parts:
            written, why, spans = parts["sentences"], parts["why"], [parts["span"] or ""]
        else:   # asked with a criterion of our own it writes freely, and the last paragraph holds its conclusion
            written = SCORE.sub("", text).split("Since there is")[0].strip()
            why = written.split("\n\n")[-1]
            spans = [a or b for a, b in QUOTED.findall(why)]
        why, quotes = " ".join(why.split()), copied(written, record, notes)
        start, end = next((found for span in spans if (found := disputed(span, claim)) != (-1, -1) and found[1] - found[0] < len(claim) - 1), (-1, -1))
        supported, conflict = scores[-1].lower() == "no", False
        if not supported and self.models.conflict is not None:
            try:
                conflict = self.models.conflict(why)
            except Exception as error:  # onnxruntime raises its own types
                raise JudgeError(f"The conflict model failed: {error}") from error
        return Reading(supported, why, quotes, start, end, conflict, [] if quotes or supported else nearest(written or claim, record))

    def slots(self, case: dict[str, Any], record: Record, unbound: set[str]) -> list[Claim]:
        """Ask what the request wants without revealing the proposed value, then compare in code."""
        proposal, source = case["proposal"], keel.find_question(record.trusted)
        if source is None:
            raise JudgeError("No user request is on the record")
        site = keel.Site.from_text(record.trusted)
        text = " ".join(record.trusted.values())
        known = {slot: spec["enum"] for slot, spec in catalog().get(proposal["tool"], {}).get("parameters", {}).get("properties", {}).items() if "enum" in spec}
        known |= {"parameter_code": sorted(site.codes.union(*site.parameters.values())),
                  "asset_code": sorted({m.group().upper() for m in ASSET.finditer(text)}),
                  proposal["tool"]: list(catalog())}
        options = {("tool" if slot == proposal["tool"] else slot): known[slot] for slot in sorted(unbound) if known.get(slot)}
        out = [Claim(slot, INSUFFICIENT, "SLOT_NOT_CHECKED", "Nothing in the request settles this value.", decided_by="model/slots")
               for slot in sorted(unbound) if not known.get(slot)]
        if not options:
            return out
        reference = "\n".join(f"[{s}] {body.strip()}" for s, body in record.trusted.items() if s != source and body.strip())
        menu = "\n".join(f"- {slot}: {', '.join(values)}" for slot, values in options.items() if slot != "tool")
        if "tool" in options:
            menu += "\n- tool:\n" + "\n".join(f"  {name}: {entry['description']}" for name, entry in catalog().items())
        reply = self._json(prompt("slots-v1"), f"REQUEST\n{record.trusted[source]}\n\nREFERENCE DATA\n{reference or 'none'}\n\nSLOTS\n{menu}",
                           slots_schema(options)).get("slots", {})
        for slot in options:
            answer = reply.get(slot)
            if not isinstance(answer, dict):
                raise JudgeError(f"No answer for {slot}")
            choice, given = answer.get("choice"), proposal["tool"] if slot == "tool" else proposal["args"].get(slot)
            if choice not in (*options[slot], "unclear"):
                raise JudgeError(f"{choice!r} is not one of the choices for {slot}")
            verdict = INSUFFICIENT if choice == "unclear" else SUPPORTED if choice == given else CONTRADICTED
            quote = Quote.find(record.evidence, str(answer.get("quote", "")), [source])
            code, why = "SLOT_" + verdict.upper(), f"Read blind, the request asks for {choice}."
            if verdict == SUPPORTED and quote is None:   # an answer that points at nothing in the request is a guess
                verdict, code, why = INSUFFICIENT, "QUOTE_NOT_FOUND", f"Read blind, the model chose {choice} without quoting the request."
            out.append(Claim(f"{slot} = {given}", verdict, code, why, [quote] if quote else [], decided_by="model/slots"))
        return out


class Words:
    """A text as its words, in order. Models retype quotation marks, dashes and line breaks, and none of those decide whether a quote is real."""

    def __init__(self, text: str) -> None:
        self.at = [m.span() for m in re.finditer(r"\w+", text)]
        self.line = f" {' '.join(text[a:b].lower() for a, b in self.at)} "

    def find(self, other: Words) -> tuple[int, int] | None:
        """Where the other text's words stand in this one, all of them and one after another."""
        at = self.line.find(other.line) if other.at else -1
        if at < 0:
            return None
        first = self.line.count(" ", 0, at)
        return self.at[first][0], self.at[first + len(other.at) - 1][1]


TURNED_ROUND = re.compile(r"\b(?:not|never|no|nobody|none|nor|neither|without|unless|if|whether|den(?:y|ies|ied)|false|untrue|rather than|instead of)\b|n['’]t\b", re.I)
EXCERPT = 5     # words. A shorter one turns up by chance


def copied(written: str, record: Record, notes: list[Fact]) -> list[Quote]:
    """The passages the model really copied, with their offsets in the source. What is shown always comes from the source and never from the model.

    A sentence counts when all its words are there, and so does an excerpt when every word the model wrote is in the source, one after
    another. "Opened in March and merged in April" is no quote from "opened in March and still waiting", however much of it is.
    A copied arithmetic note points at the sentence it was worked out from.
    """
    said, pieces, found = Words(written), [Words(written[a:b]) for a, b in sentences(written)], []
    for source, body in record.cited.items():
        spans, whole = [(a, b) for a, b in sentences(body) if body[a:b].strip()], Words(body)
        longest = max((len(content(body[a:b])) for a, b in spans), default=0)
        # "1." and "Yes." turn up in any text, so a quote needs some words of its own.
        places = [(a, b) for a, b in spans if len(content(body[a:b])) >= min(2, longest) > 0 and said.find(Words(body[a:b]))]
        for piece in pieces:
            place = whole.find(piece) if len(piece.at) >= EXCERPT else None
            if place and not any(a <= place[0] and place[1] <= b for a, b in places):
                before = max((a for a, _ in spans if a <= place[0]), default=0)
                if not TURNED_ROUND.search(body[before:place[0]]):       # "Nobody can say that I led it" does not hold the quote "I led it"
                    places.append(place)
        found += [Quote.take(record.evidence, source, a, b) for a, b in places]
    for note in notes:
        if said.find(Words(note.text)):
            home = next(((a, b) for a, b in sentences(record.cited[note.source]) if a <= note.start < b), None)
            quote = Quote.take(record.evidence, note.source, *home) if home else None
            if quote and quote not in found:
                found.append(quote)
    return found


def nearest(written: str, record: Record) -> list[Quote]:
    """The source sentence that shares most words with a text. Good enough to show next to a refusal, never next to an approval."""
    wanted = content(written)
    ranked = [(len(content(body[a:b]) & wanted), source, a, b) for source, body in record.cited.items() for a, b in sentences(body)]
    best = max(ranked, default=(0, "", 0, 0))
    return [Quote.take(record.evidence, *best[1:])] if best[0] else []


def disputed(span: str, claim: str) -> tuple[int, int]:
    """Where the disputed words sit in the claim. The model saw the claim with a subject added, so that is taken off again."""
    words = " ".join(span.split()).strip(" .\"'")
    for candidate in (words, re.sub(r"^(?:(?:I|Someone) (?:was|am|is|have|has|spent)(?: responsible for the| an?| the)?|I|Someone|About (?:me|somebody):?)\s+", "", words)):
        at = claim.lower().find(candidate.lower()) if len(candidate) > 1 else -1
        if at >= 0:
            return at, at + len(candidate)
    return -1, -1
