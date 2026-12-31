"""Typed checks for résumé claims.

Numbers, units and dates are settled in `amounts`, which may refute a line. The checks in this file match wording, and
wording is where they go wrong: written by one person about software projects, the checks of v0.1 refused 40 of 78 true
lines from kitchens, farms, wards and choirs. So here a check only raises a doubt. It says what looks off and which
question would settle it, and the reader decides.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from typing import NamedTuple

from .. import quantity as qty
from ..dates import WEEKDAY
from ..evidence import Record
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..text import STOP, clause_around, concept, content, sentence_at, sentences, stem, tokens
from . import amounts, links
from .amounts import figures, finding, passage, quote_at, topic

Span = tuple[int, int]
Place = tuple[str, int, int]   # a source and a sentence in it


def doubt(line: str, span: Span, verdict: str, code: str, why: str, quotes: Iterable[Quote] = ()) -> Claim:
    return finding(line, span, verdict, code, why, quotes, firm=False)


def places(docs: dict[str, str]) -> list[Place]:
    return [(source, a, b) for source, body in docs.items() for a, b in sentences(body)]


def matching(record: Record, pattern: re.Pattern[str] | str, docs: dict[str, str] | None = None) -> list[Place]:
    docs, look = record.trusted if docs is None else docs, re.compile(pattern, re.I) if isinstance(pattern, str) else pattern
    return [(s, a, b) for s, a, b in places(docs) if look.search(docs[s][a:b])]


def closest(line: str, record: Record, docs: dict[str, str] | None = None) -> list[Place]:
    """The sentences that share most of the line's own words. Only these may say anything about it."""
    docs, wanted = record.trusted if docs is None else docs, topic(line) - STAGE_WORDS
    ranked = [(len(topic(docs[s][a:b]) & wanted), (s, a, b)) for s, a, b in places(docs)]
    best = max((score for score, _ in ranked), default=0)
    return [place for score, place in ranked if score == best and best]


def cite(record: Record, found: Iterable[Place]) -> list[Quote]:
    return [Quote.take(record.evidence, *place) for place in found]


# --- which measure, which label --------------------------------------------------------------------------------

METRICS = {concept(w) for w in ["accuracy", "precision", "recall", "coverage", "conversion", "uptime", "retention", "churn", "satisfaction", "availability", "throughput", "error", "sensitivity", "specificity"]}
STATISTIC = {"median": "median", "average": "average", "mean": "average", "p95": "95th percentile", "p99": "99th percentile", "95th percentile": "95th percentile",
             "99th percentile": "99th percentile", "90th percentile": "90th percentile", "peak": "maximum", "maximum": "maximum", "minimum": "minimum"}
NAMES_STATISTIC = re.compile(rf"\b(?:{'|'.join(sorted(STATISTIC, key=len, reverse=True))})\b", re.I)


def _metric(text: str, q: qty.Quantity) -> tuple[str, ...]:
    """The measure a percentage belongs to: "line coverage" and "branch coverage" are different measures."""
    named = [concept(n) for n in q.nouns]
    if any(n in METRICS for n in named):
        return tuple(named[:[n in METRICS for n in named].index(True) + 1])
    before = [concept(t.text) for t in tokens(text[max(0, q.start - 40):q.start])]
    return tuple(w for w in before if w in METRICS)[-1:]


def check_metric(line: str, record: Record) -> list[Claim]:
    """A median told as a 99th percentile, or precision told as accuracy. The number agrees, so only the name gives it away."""
    out, page = [], figures(record)
    said = NAMES_STATISTIC.search(line)
    recorded = {STATISTIC[m.group().lower()]: (source, m.start()) for source, body in record.cited.items() for m in NAMES_STATISTIC.finditer(body)}
    if said and recorded and STATISTIC[said.group().lower()] not in recorded:
        name, (source, at) = next(iter(recorded.items()))
        out.append(doubt(line, said.span(), CONTRADICTED, "METRIC_CHANGED", f"The record gives the {name}, not the {STATISTIC[said.group().lower()]}.", quote_at(record, source, at)))
    for q in qty.extract(line):
        claimed = _metric(line, q) if q.dimension == "percent" else ()
        there = {e: _metric(page.docs[e.source], e) for e in page.direct if e.dimension == "percent"}
        exact = [e for e in there if qty.satisfies(q, e)]
        if not claimed or not exact or any(there[e] in (claimed, ()) for e in exact):
            continue
        real, name = next((e for e, metric in there.items() if metric == claimed), None), " ".join(there[exact[0]])
        out.append(doubt(line, clause_around(line, q.start, q.end), CONTRADICTED if real else INSUFFICIENT, "METRIC_CHANGED",
                         f"{q.shown} is {name}. {' '.join(claimed)} is {real.shown}." if real else f"{q.shown} is {name}, and {' '.join(claimed)} is not recorded.",
                         quote_at(record, exact[0].source, exact[0].start)))
    return out


def _clauses(text: str) -> list[Span]:
    spans, start = [], 0
    for m in re.finditer(r"[,;:]\s+|[.!?]\s+(?=[A-Z0-9])|\s(?:and|plus|but|while|whereas|then)\s", text):
        spans.append((start, m.start()))
        start = m.end()
    return [*spans, (start, len(text))]


def _segment(q: qty.Quantity, body: str) -> set[str]:
    """Words attached to a number: from the number to the next clause break or the next number."""
    rest = re.split(r"[,.;:()]|\s\d", body[q.end:q.end + 60])[0]
    return {concept(t.text) for t in tokens(rest) if t.low not in STOP}


def check_labels(line: str, record: Record) -> list[Claim]:
    """"5,000 registered, 600 active" told as "5,000 active": the number is real and sits with the wrong word."""
    page, out = figures(record), []
    for q in qty.extract(line):
        if q.dimension != "count" or not q.is_point or q.guessed:      # a noun that was only guessed cannot be the wrong one
            continue
        there = [(e, _segment(e, page.docs[e.source]) | {concept(n) for n in e.nouns}) for e in page.direct if e.dimension == "count"]
        matched = [(e, words) for e, words in there if qty.satisfies(q, e)]
        for word in q.nouns if matched else ():
            owner = next((e for e, words in there if concept(word) in words and qty.rules_out(q, e)), None)
            if owner and not any(concept(word) in words for _, words in matched):
                out.append(doubt(line, clause_around(line, q.start, q.end), CONTRADICTED, "COUNTED_UNIT_CHANGED",
                                 f"{matched[0][0].shown} is not the '{word}' figure. The record gives {owner.shown} for that.", quote_at(record, owner.source, owner.start)))
                break
    for source, body in record.cited.items():
        clauses, within = _clauses(body), {}
        for e in page.direct:
            if e.source == source:
                within.setdefault(sentence_at(clauses, e.start), []).append(e)
        parts = [(a, b, content(body[a:b]) | {concept(n) for e in within.get((a, b), []) for n in e.nouns}, within.get((a, b), [])) for a, b in clauses]
        numbered, spread = [p for p in parts if p[3]], Counter(w for p in parts for w in p[2])
        if len(numbered) < 2 or any(m.source == source for m in page.moves):   # "12% before and 7% after" is one thing measured twice
            continue
        for start, end in _clauses(line):
            said = [q for q in qty.extract(line) if start <= q.start < end and q.is_point]
            home = [p for p in numbered if any(len(said) == 1 and e.dimension == said[0].dimension and qty.satisfies(said[0], e) for e in p[3])]
            if len(home) != 1 or any(qty.OF_THEM.match(body, e.end) for e in home[0][3]):
                continue
            words = content(line[start:end])
            for a, b, near, values in numbered:
                stray = {w for w in words & near if w not in home[0][2] and spread[w] == 1}
                rival = [e for e in values if e.dimension == said[0].dimension and qty.rules_out(said[0], e) and not qty.per_unit(e, body)]
                if stray and rival and len(words & near) >= len(words & home[0][2]) - 2:
                    out.append(doubt(line, (start, end), CONTRADICTED, "BELONGS_TO_ANOTHER_ITEM",
                                     f"{said[0].shown} describes something else here. The record gives {rival[0].shown} for this.", [Quote.take(record.evidence, source, a, b)]))
                    break
    return out


def check_better_source(line: str, record: Record) -> list[Claim]:
    """The cited note is about one shop, and another note about the shop in the line gives another number."""
    wanted, everywhere = topic(line), figures(record, cited=False)
    fit = {s: len(topic(body) & wanted) for s, body in record.trusted.items()}
    cited = max((fit[s] for s in record.cited), default=0)
    for q in qty.extract(line):
        rival = next((e for e in everywhere.direct if e.source not in record.citations and fit[e.source] > cited and e.dimension == q.dimension == "count"
                      and qty.same_noun(q, e) and qty.rules_out(q, e)), None)
        if rival and any(e.source in record.citations and e.dimension == "count" and qty.same_noun(q, e) and qty.satisfies(q, e) for e in everywhere.direct):
            return [doubt(line, clause_around(line, q.start, q.end), CONTRADICTED, "BELONGS_TO_ANOTHER_ITEM",
                          f"{q.shown} may describe something else. {rival.source} gives {rival.shown}.", quote_at(record, rival.source, rival.start))]
    return []


# --- who did it, and in what role --------------------------------------------------------------------------------

LEAD = re.compile(r"\b(?:led|leads?|leading|headed|managed|manages|managing|directed(?! (?:by|callers|visitors|traffic|people|customers|guests|patients)\b)|supervis(?:ed|es|ing)(?! learning)|spearheaded|oversaw|oversees|ran the (?:team|crew|shift|kitchen|ward|shop))\b", re.I)
LEADS = re.compile(rf"{LEAD.pattern}|\b(?:in charge of|head of|headed|(?:team|project|shift|crew|section|tech|floor|site|deputy|ward) (?:lead|leader|manager|head)|captain|foreman|supervisor|manager|coordinator|chair(?:ed|s)?|lead\b)", re.I)
KEEPS_IT = re.compile(r"\b(?:maintain(?:s|ed)?|owned|owns)\b(?!\s+(?:by|contact|relations|standards|records|order)\b)", re.I)       # one bug fix does not make anybody the maintainer
KEPT_IT = re.compile(r"\bmaintain(?:s|ed|ing)?\b|\bmaintenance\b|\blook(?:s|ed|ing)? after\b|\bresponsib|\bin charge\b|\bupkeep\b|\bke(?:ep|eps|pt|eping)\b|\bown(?:s|ed|er|ing)?\b|\bmine\b|\bcar(?:e|ed|ing) (?:for|of)\b|\brun(?:s|ning)?\b|\bran\b|"
                     r"\b(?:every|each) (?:day|week|month|year)\b|\b(?:daily|weekly|monthly|yearly|regularly)\b|\bserviced?\b|\bupdat(?:e|es|ed|ing)\b|\bsince\b|"
                     r"\b(?:am|was|became|as|me|I'm)\s+(?:an?\s+|the\s+|its\s+|one of the\s+)?(?:[\w-]+\s+)?(?:co-)?maintainers?\b|\bjoined the maintainers\b|\bco-maintainer\b", re.I)
ANOTHER_KEEPER = re.compile(r"\b(?:the|an?|its|their|his|her|one of the)\s+(?:[\w-]+\s+)?maintainers?\b", re.I)
OTHER_LEAD = re.compile(r"\b(?:sole |only |project |team )?(?:lead|leader|manager|head|director)\b|\bled by\b", re.I)
MYSELF = re.compile(r"\b(?:I|me|my|myself|mine)\b|\bthe applicant\b")
NOT_A_NAME = (r"I|We|It|This|That|These|Those|There|The|My|Our|His|Her|Their|In|On|At|For|From|With|After|Before|When|While|During|As|Also|Then|Later|Now|Once|Twice|Still|Even|Just|Only|First|Next|Last|Again|"
              r"Often|Always|Sometimes|Never|Mostly|Mainly|Usually|Regularly|Occasionally|Recently|Previously|Currently|Finally|Together|Both|All|Some|Most|Each|Every\w*|Nobody|Team|Group|"
              r"One|Two|Three|Four|Five|Six|Seven|Eight|Nine|Ten|Eleven|Twelve|Several|Many|Half|Not|No|None|Nothing|"
              r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)days?|January|February|March|April|May|June|July|August|September|October|November|December|Spring|Summer|Autumn|Winter")
NAME = rf"(?!(?:{NOT_A_NAME})\b)[A-ZÀ-ÖØ-ÞĀ-Ž][a-zà-öø-ÿā-ž]+(?:[-'’][A-ZÀ-ÖØ-Þ]?[a-zà-öø-ÿā-ž]+)?"
NAMED_PERSON = re.compile(rf"\b{NAME}(?:\s+{NAME})?\b")
SOLE = re.compile(r"\b(?:single[- ]handed(?:ly)?|on my own|sole(?:ly)?|alone|independently|personally|by myself|entirely myself)\b", re.I)
SHARED = re.compile(r"\b(?:pair[- ]programmed|together with|with a colleague|alongside (?:[A-Z]|an? |two |three |my colleague)|co-?(?:wrote|built|authored)|jointly|[A-Z]\w+ and I|I and [A-Z]\w+|(?:two|three|four|five|six|seven|eight|nine|ten|\d+|both|all|some) of us|between us)\b", re.I)
TEAM = re.compile(r"\b(?:the \w+ team|one of (?:\w+) members|as a member|our team|we)\b", re.I)
DESIGNED = re.compile(r"\barchitected\b|\bdesigned the architecture\b", re.I)
OTHERS_DESIGN = re.compile(r"\barchitecture (?:written|designed|drawn|created) by\b", re.I)


def check_ownership(line: str, record: Record) -> list[Claim]:
    out = []
    m = None if re.search(r"\bled by\b|\bhelp(?:ed|s)? (?:to )?lead", line, re.I) else LEAD.search(line)
    if m and not re.match(r"\s+(?:to|time)\b", line[m.end():]) and not re.search(r"\bbudget\b", line[m.end():m.end() + 40], re.I):
        near = closest(line, record)
        named = [p for p in near + matching(record, OTHER_LEAD) if OTHER_LEAD.search(_words(record, p)) and _names_somebody(_words(record, p))]
        own = [p for p in matching(record, LEADS, record.cited) if p not in named]
        span = clause_around(line, m.start(), m.end())
        if not own and named:
            out.append(doubt(line, span, CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", "The record names somebody else in this role.", cite(record, named[:1])))
        elif not own:
            out.append(doubt(line, span, INSUFFICIENT, "OWNERSHIP_NOT_ESTABLISHED", f"The record shows this work. It does not say that the applicant {m.group().lower()} it.", cite(record, near[:1])))
    if (m := KEEPS_IT.search(line)) and not matching(record, KEPT_IT, record.cited):
        thing, span = _object_after(line[m.end():]), clause_around(line, m.start(), m.end())
        about = [p for p in places(record.cited) if thing & _things(_words(record, p))]
        if any(CODE_CHANGE.search(_words(record, p)) for p in about):
            if keeper := matching(record, ANOTHER_KEEPER, record.cited):
                out.append(finding(line, span, CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", "The record speaks of a maintainer who is somebody else.", cite(record, keeper[:1])))
            else:
                out.append(doubt(line, span, INSUFFICIENT, "OWNERSHIP_NOT_ESTABLISHED", f"The record shows work on this. It does not say that the applicant {m.group().lower()} it.", cite(record, about[:1])))
    if (m := SOLE.search(line)) and not matching(record, SOLE, record.cited):
        shared = matching(record, SHARED)
        out.append(doubt(line, clause_around(line, m.start(), m.end()), CONTRADICTED if shared else INSUFFICIENT, "SHARED_WORK_CLAIMED_ALONE" if shared else "OWNERSHIP_NOT_ESTABLISHED",
                         "The record credits more than one person." if shared else "The record does not say who did which part.", cite(record, shared or matching(record, TEAM))[:2]))
    if (m := DESIGNED.search(line)) and (other := matching(record, OTHERS_DESIGN)):
        out.append(doubt(line, clause_around(line, m.start(), m.end()), CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", "The record credits the architecture to somebody else.", cite(record, other)))
    return out


def _names_somebody(sentence: str) -> bool:
    """Does the sentence name a person other than the applicant? The first word of a note is a verb more often than a name."""
    first = re.match(r"\W*([A-Z][a-z]+)", sentence)
    names = [m for m in NAMED_PERSON.finditer(sentence) if not (first and m.start() == first.start(1) and (_past(first[1].lower()) or " " not in m.group() and first[1].lower().endswith("ing")))]
    return bool(names) and not MYSELF.search(sentence)


def _words(record: Record, place: Place) -> str:
    source, a, b = place
    return record.facts[source][a:b]


VERBS = """build design lead manage fix add train translate organise organize present test deploy migrate set give run take do make write paint cook draw teach coach host judge edit record
sew sing plan direct handle carry perform conduct install repair bake plant film chair deliver drive sell mend sort clean plaster lay prepare pick choose treat
draft sketch invent found compose illustrate photograph program programme code configure wire weld assemble knit supervise mentor recruit hire launch introduce negotiate arrange
rewrite rebuild redesign redraw redo restore renovate refurbish upgrade update debug refactor automate integrate calibrate maintain inspect audit reconcile proofread summarise summarize document
clear change swap move sweep wash mop iron pack load unload weigh count check order buy place file type answer sign send print fold trim mow dig feed milk shear groom sand solder tile lift hang fit fill turn
stack restock price serve pour mix knead slice chop fry grill guide show explain brief referee schedule cancel invoice pay collect research interview survey analyse analyze calculate simulate compare evaluate
review moderate tutor assess mark grade bathe bandage vaccinate examine diagnose prescribe operate tune shoot saw carve weave print bind decorate wallpaper varnish polish sharpen trap catch brew roast butcher
stitch embroider crochet dye cut cater animate record mix master dub subtitle typeset engrave forge cast mould""".split()  # noqa: SIM905
IRREGULAR_FORMS = {"did": "do", "done": "do", "taught": "teach", "drew": "draw", "drawn": "draw", "sang": "sing", "sung": "sing", "led": "lead", "built": "build", "drove": "drive", "driven": "drive", "laid": "lay",
                   "chose": "choose", "chosen": "choose", "gave": "give", "given": "give", "took": "take", "taken": "take", "ran": "run", "made": "make", "wrote": "write", "written": "write", "sold": "sell", "sewn": "sew",
                   "rewrote": "rewrite", "rewritten": "rewrite", "rebuilt": "rebuild", "redrew": "redraw", "redid": "redo", "redone": "redo", "swept": "sweep", "bought": "buy", "sent": "send", "dug": "dig", "fed": "feed",
                   "hung": "hang", "paid": "pay", "shown": "show", "shot": "shoot", "sawn": "saw", "wove": "weave", "woven": "weave", "bound": "bind", "caught": "catch"}
# "I repair bikes" and "to repair bikes", but not "a bike repair day".
A_VERB_HERE = re.compile(r"(?:^|\b(?:I|we|you|they|he|she|who|to|and|also|then|always|usually|often|sometimes|did|do|does|can|could|will|would|should|must|may|not))\s*$", re.I)


def _forms(verb: str) -> set[str]:
    """"Bake" with "bakes", "baked" and "baking". Forms that do not exist, such as "planed" for "plan", do no harm here."""
    root = verb.removesuffix("e")
    return {verb, f"{verb}s", f"{verb}es", f"{root}ed", f"{root}ing", f"{verb}{verb[-1]}ed", f"{verb}{verb[-1]}ing", re.sub("y$", "ies", verb), re.sub("y$", "ied", verb)}


ACTION = {form: concept(verb) for verb in VERBS for form in _forms(verb)} | {form: concept(verb) for form, verb in IRREGULAR_FORMS.items()}
MADE = set(ACTION.values())


def _doing(word: str) -> str:
    """"Ran", "runs" and "running" name one action."""
    return ACTION.get(word.lower()) or concept(word)


SOMEBODY = (r"intern|manager|colleague|professor|lecturer|supervisor|engineer|developer|designer|contractor|consultant|vendor|agency|supplier|founder|"
            r"director|friend|classmate|teammate|student|volunteer|lead|analyst|architect|"
            r"artist|scientist|specialist|technician|librarian|teacher|coach|assistant|coordinator|editor|writer|photographer|freelancer")
SOMEBODY_ELSE = (rf"{SOMEBODY}|vet|doctor|nurse|surgeon|dentist|midwife|paramedic|pharmacist|chef|cook|baker|boss|owner|foreman|secretary|treasurer|captain|organi[sz]er|instructor|tutor|trainer|curator|conductor|"
                 r"plumber|electrician|builder|carpenter|roofer|mechanic|accountant|driver|farmer|gardener|neighbou?r|partner|husband|wife|brother|sister|father|mother|dad|mum|uncle|aunt|cousin")
WITH_A_ROLE = rf"(?i:the|an?|my|our|another|one|two|three|four|five|some|several|other)\s+(?:[\w-]+\s+){{0,3}}?(?i:{SOMEBODY_ELSE})s?\b"
OTHER_PERSON = re.compile(rf"{WITH_A_ROLE}(?:\s+{NAME}(?:\s+{NAME})?)?(?:\s+(?:before me|there|alone))?|{NAME}(?:\s+{NAME})?|IT\b|(?P<refers>(?i:he|she|they|who)\b)")
JUST_A_PERSON = re.compile(rf"(?i:the|my|our|another)\s+(?:[\w-]+\s+){{0,3}}?(?i:{SOMEBODY_ELSE})s?(?:\s+{NAME}(?:\s+{NAME})?)?\s*")
UP_TO_THE_VERB = re.compile(r"\s+(?:(?:had|has|have|then|later|only|also|always|usually|mostly|already)\s+)*(?:(?:from|at|in|of)\s+[^,.;]{1,30}\s+)?")
BY_OTHER = re.compile(rf"\b(?P<verb>[a-z]+)\s+by\s+(?!me\b|us\b)(?P<who>(?:my |the |our |an? )?(?:[\w-]+\s+){{0,2}}?(?:{SOMEBODY_ELSE})\b|{NAME}(?:\s+{NAME})?)")


def _things(text: str) -> set[str]:
    return {concept(t.text) for t in tokens(text) if t.low not in STOP and not t.text[0].isdigit() and not re.fullmatch(qty.WORDS, t.low)}


def _object_after(text: str) -> set[str]:
    """The thing a verb acts on: the words up to the first preposition, comma or joining word."""
    return _things(re.split(r"[,.;:()]|\b(?:with|in|for|to|that|which|using|on|from|at|by|and|of|after|into|as|so)\b", text, maxsplit=1)[0])


def _object_before(text: str) -> set[str]:
    """What was "written by the chef": all of "the leak in the boat house was", but only the plan in "built the shed from a plan"."""
    if re.search(r"\b(?:was|were|is|are|been|being|got)\s+(?:\w+\s+)?$", text) and _things(text):
        return _things(text)
    return next(filter(None, map(_things, reversed(re.split(r"[,.;:()]|\b(?:with|in|for|to|that|which|using|on|from|at|by|and|after|into|as|so)\b", text)))), set())


BY_ANYBODY = re.compile(r"\b(?P<verb>[a-z]+)\s+by\s+(?P<who>(?:my|the|our|an?|another|two|three|four|five|some)\s+[^,.;]+)")
A_NOUN_FOLLOWS = re.compile(r"(?i:the|an?|my|our|their|his|her|its|another|this|that|one|two|three|four|five|some|several|both)\s+(?=[a-z])")
OUR_GROUP = re.compile(r"\b(?:team|group|class|crew|club|family|band|choir|society|of us)\b", re.I)
AT_SOME_TIME = re.compile(r"\s*(?:last|this|next|every|each|once|twice|again|early|late|today|yesterday|daily|weekly|monthly)\b", re.I)
A_THING_DID = "a thing"       # "the parser cut errors by half": nobody's work is named, neither the writer's nor another person's
ANYBODY_DID = re.compile(r"(?i:the|an?|another)\s+(?!(?:[\w-]+\s+){0,2}(?:team|group|class|crew|club|family|\w+ of us)\b)(?:[\w-]+\s+){0,2}?[\w-]+(?=\s+did\s+(?:both|all|them|those|these|the (?:lot|rest|whole thing))\b)")
DID_THEM = re.compile(r"\s*(?:both|all|them|it|those|these|that|the (?:lot|rest|whole thing))\b", re.I)
WITH_ME = re.compile(r"\b(?:with|and) me\b", re.I)
STILL_THE_SAME = re.compile(r"(?:,|\band|\bthen|\bplus)\s+$", re.I)          # after a semicolon or "but", an unspoken subject is the writer again
JOINING = re.compile(r"(?:(?:and|but|then|while|whereas|so|or)\s+)*", re.I)


class Deed(NamedTuple):
    action: str
    thing: set[str]
    who: str = ""            # empty means the person who wrote the note


def _acts(clause: str, before: str = "") -> list[Deed]:
    """What is done in a clause, and to what. "The map in React" and "its backend" carry on with the verb before them."""
    done = [t for t in tokens(clause) if _doing(t.text) in MADE and not re.match(r"\s+by\b", clause[t.end:])
            and (_past(t.low) or t.low.endswith("ing") or A_VERB_HERE.search(clause[:t.start]))]
    # "Joists treated" and "the old floor was lifted" name the thing first.
    acts = [Deed(_doing(t.text), _object_after(clause[t.end:]) or (_object_before(clause[:t.start]) if _past(t.low) else set())) for t in done]
    first = next(iter(tokens(clause)), None)
    goes_on = first and not _past(first.low) and (not acts or not acts[0].thing or first.low in ("the", "a", "an", "its", "their", "his", "her", "our", "my", "both", "all"))
    return [Deed(before, _object_after(clause)), *acts] if before and goes_on else acts


def _somebody(clause: str) -> tuple[str, int] | None:
    """The other person a clause begins with, and where the verb starts: "the chef from the hotel | made"."""
    if m := ANYBODY_DID.match(clause):
        return m.group(), m.end() + 1
    m = OTHER_PERSON.match(clause)
    verb = next((t for t in tokens(clause[m.end():]) if _past(t.low) or _doing(t.text) in MADE), None) if m else None
    if not verb or re.match(r"\s+not\b", clause[m.end() + verb.end:]) or not UP_TO_THE_VERB.fullmatch(clause[m.end():m.end() + verb.start]) or not (_past(verb.low) or verb.low.endswith("s") or re.match(r"\w+\s.*s$|they", m.group(), re.I)):
        return None             # "Assistant cook" is a job and nobody called Assistant
    return m.group(), m.end() + verb.start


def _subject(clause: str) -> tuple[str, int] | None:
    """What stands before the verb when it is on no list of persons: "the smith | mended two gates", "the parser | cut errors by half"."""
    if not (m := A_NOUN_FOLLOWS.match(clause)):
        return None
    verb = next((t for t in tokens(clause[m.end():]) if _past(t.low) or _doing(t.text) in MADE), None)
    said, rest = (clause[m.end():m.end() + verb.start], clause[m.end() + verb.end:]) if verb else ("", "")
    # "Two gates mended" and "the roof repaired last spring" name what was done, and "the stage I built" says who.
    if not said.strip() or _doing(verb.text) not in MADE or not (_past(verb.low) or verb.low.endswith("s")) or MYSELF.search(said) or OUR_GROUP.search(said) or AT_SOME_TIME.match(rest) or not (_object_after(rest) or DID_THEM.match(rest)):
        return None
    return clause[:m.end() + verb.start], m.end() + verb.start


def _deeds(text: str, a: int, b: int) -> list[Deed]:
    """Who did what in one sentence of a note, clause by clause."""
    said, out, who, action = text[a:b], [], "", ""
    for start, end in _clauses(said):
        start += JOINING.match(said[start:end]).end()
        clause, person = said[start:end], None
        if MYSELF.search(clause) and not JUST_A_PERSON.match(clause) or not STILL_THE_SAME.search(said[:start]):
            who = ""
        if not WITH_ME.search(clause):
            person = _somebody(clause) or _subject(clause)
            if person and not OTHER_PERSON.match(person[0]) and not ANYBODY_DID.match(clause) and (not _a_person(person[0]) or _was_made(_head(person[0]), text)):
                person = A_THING_DID, person[1]
        if person:
            who = person[0] if not re.fullmatch("he|she|they|who", person[0], re.I) else text[max(0, a - 200):a + start] or person[0]
            rest = clause[person[1]:]
            verb = next(iter(tokens(rest)))
            acts = [Deed(_doing(verb.text), _object_after(rest[verb.end:]))] if _doing(verb.text) in MADE else _acts(rest) if MYSELF.search(rest) else []
            if _doing(verb.text) in MADE and DID_THEM.match(rest[verb.end:]):          # "Two caesareans. The vet did both."
                acts = [Deed(acts[0].action, content(text[:a + start].rstrip(" .,;").rpartition(".")[2]))]
            elif _doing(verb.text) not in MADE and acts:
                who = ""        # "The manager asked me to write the rota"
        elif (m := BY_OTHER.search(clause) or (n := BY_ANYBODY.search(clause)) and _a_person(n["who"]) and n) and _doing(m["verb"]) in MADE:
            out.append(Deed(_doing(m["verb"]), _object_before(clause[:m.start()]) or _object_before(said[:start]), m["who"]))
            acts = _acts(clause[:m.start()])
        else:
            if JUST_A_PERSON.fullmatch(clause):
                who = clause
            acts = _acts(clause, action)
            acts = acts[:1] if who else acts
        out += [deed._replace(who=who) for deed in acts]
        action = acts[0].action if acts else action
    return out


def _credited(who: str, line: str) -> bool:
    """The line names the other person itself, as in "supported the chef who wrote the menu"."""
    if names := [name for name in re.findall(NAME, who) if not _past(name.lower())]:
        return any(re.search(rf"\b{re.escape(name)}\b", line) for name in names)
    role = m.group() if (m := re.search(rf"\b(?:{SOMEBODY_ELSE})(?=s?\b)", who, re.I)) else _head(who)
    return bool(role and re.search(rf"(?<!\bas )\b(?:the|my|our|an?|another|two|by|with|for|other)\s+(?:[\w-]+\s+){{0,2}}{re.escape(role)}", line, re.I))


def done_by_the_writer(words: str, record: Record) -> bool:
    """The notes tell this of whoever wrote them: the same action on the same thing, and nobody else as its subject. A letter tells it of the applicant."""
    said = next(iter(_acts(words)), None)
    return bool(said and said.thing) and any(said.action == d.action and said.thing & d.thing for source, a, b in places(record.cited) for d in _deeds(record.cited[source], a, b) if not d.who or source in record.letters)


def check_actor(line: str, record: Record) -> list[Claim]:
    """Work the record credits to somebody else: the same action on the same object."""
    others, own = [], []
    for source, a, b in places(record.trusted):
        for deed in _deeds(record.trusted[source], a, b):
            if not deed.who or source in record.letters:         # in a reference, the person named is the applicant
                own.append(deed)
            elif deed.who != A_THING_DID and not _credited(deed.who, line):
                others.append((deed, (source, a, b)))
    out, before = [], ""
    for start, end in _clauses(line) if others else ():
        said = next(iter(_acts(line[start:end], before)), None)
        if not said:
            continue
        before = said.action
        # "Helped lead the walks" leaves the lead to somebody else.
        helped = re.search(r"\b(?:help|assist|support)\w*\s+(?:to\s+|with\s+|in\s+)?(?P<verb>[a-z]+)", line[start:end], re.I)
        if helped and _doing(helped["verb"]) == said.action or re.search(r"\bby\s+[A-Z]|\bexisting\b", line[start:end]):
            continue
        mine = any(said.action == d.action and said.thing & d.thing for d in own)
        theirs = next((place for d, place in others if d.action in (said.action, "do") and said.thing & d.thing), None)
        if theirs and not mine:
            part = line[start:end].strip(" .")
            what = "this" if len(part) > 0.8 * len(line.strip(" .")) else f'"{part}"'
            out.append(doubt(line, (start, end), CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", f"The record seems to credit {what} to somebody else.", cite(record, [theirs])))
    return out


def statement(doubt: Claim, line: str) -> str | None:
    """What has to follow from the record before a doubt about one part of a line is settled, as a sentence of its own.

    Asked about a whole line with four true parts in it, the model waved the fifth through. Asked "I drew the map", it says no.
    """
    part = line[doubt.start:doubt.end].strip(" .,;")
    if doubt.reason_code != "ROLE_BELONGS_TO_ANOTHER" or len(part) > 0.8 * len(line.strip(" .")):
        return links.statement(doubt, line)
    first = next(iter(tokens(part)), None)
    verb = first if first and (_past(first.low) or first.low.endswith("ing") and _doing(first.text) in MADE) else next((t for t in reversed(tokens(line[:doubt.start])) if _doing(t.text) in MADE), None)
    if not verb:
        return None
    said = f"{part[:1].lower()}{part[1:]}" if verb is first else f"{verb.low} {part}"
    return f"I {'was ' if verb.low.endswith('ing') else ''}{said}."


JOB = r"(?:work|roles?|positions?|jobs?|posts?|placements?|intern\w*|employment|experience|contracts?|apprentice\w*|trainee\w*)"
CLASS = {
    "full-time": r"\bfull[- ]time\b",
    # "Paid the club's bills" and "and paid suppliers" are things somebody did with money, not a kind of job.
    "paid": rf"\bsalaried\b|\bemployed\b|\bpaid\s+(?!(?:the|an?|my|our|their|his|her|its|each|every|all)\b)(?:[\w-]+\s+){{0,2}}{JOB}\b|(?<!^)(?<!\band )(?<!\bor )(?<!\bI )(?<!\bwe )(?<!, )(?<!\. )\bpaid\b(?!\s+(?:ads?|advert\w*|media|search|social|campaigns?|marketing|traffic|subscri\w*|plans?|for|the|by|in|to|holiday|leave)\b)",
    "part-time": r"\bpart[- ]time\b|\bworking student\b|\b(?:[4-9]|1\d|2\d) hours (?:a|per) week\b", "internship": r"\bintern(?:ship|ing|s|ed)?\b", "freelance": r"\bfreelanc\w*|\bself[- ]employed\b", "volunteer": r"\bvolunt\w*|\bunpaid\b",
}
EXCLUDES = {"full-time": {"part-time", "volunteer", "internship"}, "paid": {"volunteer"}}


def classes(text: str) -> set[str]:
    return {name for name, pattern in CLASS.items() if re.search(pattern, text, re.I)} - ({"paid"} if re.search(r"\b(?:self[- ]employed|unpaid|not paid)\b", text, re.I) else set())


def check_class(line: str, record: Record) -> list[Claim]:
    """Paid, part-time, volunteer and intern work are different claims."""
    said, near, page = classes(line), closest(line, record, record.cited), figures(record)
    if said and any(amounts.adds_up(q, page) for q in qty.extract(line)):
        for p in page.periods:
            if mixed := classes(page.passage(p.source, p.start)) & EXCLUDES.get(min(said), set()):
                return [finding(line, (0, len(line)), CONTRADICTED, "EMPLOYMENT_CLASS_CHANGED", f"That counts every dated period, and one of them was {min(mixed)} work.",
                                [Quote.take(record.evidence, p.source, p.start, p.end)])]
    recorded = {name: p for p in near for name in classes(_words(record, p))}
    if not said or not recorded or said & set(recorded):
        return []
    wanted = min(said)
    clash = next((name for name in recorded if name in EXCLUDES.get(wanted, ())), None)
    m = re.search(CLASS[wanted], line, re.I)
    actual = clash or next(iter(recorded))
    return [doubt(line, m.span(), CONTRADICTED if clash else INSUFFICIENT, "EMPLOYMENT_CLASS_CHANGED", f"The record describes this work as {actual}.", cite(record, [recorded[actual]]))]


# --- wording that goes further than the record --------------------------------------------------------------------

FROM_TO = re.compile(r"\bfrom\s+(?:the\s+)?([A-Za-z][\w.+#-]*)\s+(?:in)?to\s+(?:the\s+)?([A-Za-z][\w.+#-]*)", re.I)
TO_FROM = re.compile(r"\bto\s+(?:the\s+)?([A-Za-z][\w.+#-]*)\s+from\s+(?:the\s+)?([A-Za-z][\w.+#-]*)", re.I)


def _directions(text: str) -> list[tuple[str, str, int, int]]:
    out = [(m[1].lower(), m[2].lower().rstrip("."), m.start(), m.end()) for m in FROM_TO.finditer(text)]
    return out + [(m[2].lower().rstrip("."), m[1].lower(), m.start(), m.end()) for m in TO_FROM.finditer(text)]


AN_IDEA = re.compile(r"\b(?:propos(?:e|ed|al|es|ing)|suggest(?:ed|ion|s|ing)|pitched|recommend(?:ed|ation|ing)?|(?:my|our|an|the) idea|wanted to|hoped to|asked (?:for|whether|if))\b", re.I)
PUT_IN_PLACE = re.compile(r"\b(?:introduc(?:ed|ing)|implement(?:ed|ing)|roll(?:ed|ing) out|establish(?:ed|ing)|adopt(?:ed|ing)|launch(?:ed|ing)|set(?:ting)? up|start(?:ed|ing)|brought in|put in place|install(?:ed|ing)|open(?:ed|ing)|creat(?:ed|ing))\b", re.I)
LEFT_OPEN = re.compile(r"\b(?:(?:not|n't)(?: yet)?(?: been)? (?:decided|agreed|answered|adopted|approved|accepted|introduced|implemented)|undecided|no (?:decision|answer|reply)|(?:is|are) (?:still )?(?:thinking|considering|discussing)|"
                       r"under (?:review|discussion)|turned (?:\w+ )?down|declined|rejected|said no|never happened|came to nothing|nothing came of|will (?:vote|decide|discuss))\b", re.I)
WENT_AHEAD = re.compile(r"\b(?:adopted|accepted|approved|introduced|implemented|agreed|said yes|went ahead|now|since|started|began|opened|launched|installed|rolled out|set up|in use|(?:is|are|was|were) used|runs?|ran|every (?:day|week|month|\w+day))\b", re.I)


def check_proposed(line: str, record: Record) -> list[Claim]:
    """"I proposed a camera count" told as "introduced a camera count": the idea is on record, and nothing says that it was taken up."""
    for start, end in _clauses(line):
        m = PUT_IN_PLACE.search(line, start, end)
        thing = _things(line[m.end():end]) if m and not AN_IDEA.search(line[start:end]) else set()
        for source, a, b in matching(record, AN_IDEA, record.cited) if thing else ():
            body = record.cited[source]
            about, after = _things(body[a + AN_IDEA.search(body[a:b]).start():b]), body[a:]
            done = [e for e in WENT_AHEAD.finditer(after) if not DENIED_NEARBY.search(after[:e.start()])]
            if thing & about and not done and not matching(record, PUT_IN_PLACE, {source: body}):
                left = LEFT_OPEN.search(after)
                return [doubt(line, (start, end), CONTRADICTED if left else INSUFFICIENT, "ONLY_PROPOSED",
                              "The record gives this as a proposal" + (", and it was not taken up so far." if left else ". It does not say that it was taken up."), cite(record, [(source, a, b)]))]
    return []


def check_direction(line: str, record: Record) -> list[Claim]:
    there = [(c, d, source, s, e) for source, body in record.cited.items() for c, d, s, e in _directions(body)]
    for a, b, start, end in _directions(line):
        back = next((x for x in there if (x[1], x[0]) == (a, b)), None)
        if back and not any(x[:2] == (a, b) for x in there):
            return [doubt(line, (start, end), CONTRADICTED, "DIRECTION_REVERSED", f"The record says from {back[0]} to {back[1]}.", [Quote.take(record.evidence, *back[2:])])]
    return []


PRIZE = r"(?:awards?|prizes?|medals?|trophy|trophies|scholarships?|grants?|bursary|titles?|cups?)"
WENT_ELSEWHERE = rf"\b(?:it|this|that|which|{PRIZE}) went to\b|\b(?:some(?:body|one) else|another [\w ]{{1,20}}) (?:received|got|won)\b|\bdid not (?:win|get)\b|\brunner-up\b"
# claim wording, wording that rules it out, wording that would establish it, reason code, label
STAGES: list[tuple[str, str, str, str, str]] = [
    (r"\bmerged\b|\baccepted into\b", r"\bawaiting review\b|\bnot (?:been )?merged\b|\bstill open\b|\bclosed without\b|\brejected\b",
     r"\bmerged\b|\baccepted\b", "NOT_MERGED", "merged"),
    (r"\bto production\b|(?<!\ba )(?<!work )(?<!worked )\bin production\b(?! (?:at|of)\b)|\blive users?\b|\bto live\b", r"\bsandbox\b|\bnotebook\b|\bcancelled\b|\bnever (?:deployed|shipped|released|left)\b|\bstaging\b|\bprototype only\b",
     r"\bproduction\b|\blive\b", "NOT_IN_PRODUCTION", "in production"),
    (r"\b(?:holds?|earned|completed|graduated)\b.{0,30}\b(?:degree|master|bachelor|diploma)", r"\bexpected completion\b|\benrolled\b|\bin progress\b",
     r"\b(?:awarded|graduated|completed|conferred)\b", "NOT_COMPLETED", "completed"),
    (r"\bwon\b(?! (?:back|over|round|the (?:contract|business|client|trust|support)|new)\b)|\bwinner\b|\baward-winning\b", WENT_ELSEWHERE + r"|\bwent to another\b|\blost\b"
     r"|\b(?:placed|finished|came|ranked)\s+(?:2nd|3rd|[4-9]th|\d\dth|second|third|fourth|fifth)\b",
     r"\bwon\b|\bwinners?\b|\bfirst place\b|\bcame (?:first|1st)\b|\bawarded (?:to|the)\b|\bbeat\b", "AWARD_NOT_ESTABLISHED", "won"),
    (rf"\b(?:received|got|given|awarded|earned)\b[^.;]{{0,40}}\b{PRIZE}\b", WENT_ELSEWHERE, rf"\b(?:won|winners?|received|awarded|earned|granted|first place)\b|\b(?:got|gave me|given|came with) (?:an? |the |my )?(?:[\w-]+ ){{0,3}}{PRIZE}\b",
     "AWARD_NOT_ESTABLISHED", "awarded"),
    (r"\b(?:completed|finished)\b(?!\s+(?:first|second|third|\d|in the top))", r"\b(?:starts?|begins?|will (?:start|begin))\s+(?:in|on|next)\b|\bhas not (?:yet )?started\b",
     r"\b(?:completed?|finish(?:ed)?|certificate|graduated|done|ended|passed)\b", "NOT_COMPLETED", "completed"),
    (r"\bpublished\b", r"\brejected\b|\bnot accepted\b", r"\bpublished\b|\baccepted\b", "NOT_PUBLISHED", "published"),
    (r"\bapp store\b|\bplay store\b", r"\bnever published\b", r"\b(?:app|play) store\b", "NOT_RELEASED", "in a store"),
    (r"\breal (?:hardware|users|devices)\b", r"\bno hardware\b|\bsimulat\w+ only\b", r"\breal\b|\bon hardware\b", "SETTING_CHANGED", "in a real setting"),
]
STAGE_WORDS = {concept(w) for w in ["production", "live", "release", "ship", "deploy", "launch", "deliver", "user", "real", "merge", "store", "app", "sandbox", "staging"]}
CODE_CHANGE = re.compile(r"\b(?:pull requests?|PRs?|patch(?:es)?|commits?|contributions?|bug ?fix(?:es)?|fix(?:es)?|branch|open[- ]source|upstream|repo(?:sitory)?|git(?:hub|lab))\b", re.I)
DENIED_NEARBY = re.compile(r"\b(?:not|never|no|nobody|without|yet to|until|before|hasn't|haven't|wasn't|weren't|didn't|cannot|can't|awaiting)\b[^.;,]{0,30}$", re.I)


def check_stage(line: str, record: Record) -> list[Claim]:
    out = []
    for wording, refutes, establishes, code, label in STAGES:
        m = re.search(wording, line, re.I)
        if not m or DENIED_NEARBY.search(line[:m.start()]) or code == "NOT_MERGED" and not CODE_CHANGE.search(f"{line} {' '.join(record.cited.values())}"):
            continue
        near = closest(line, record)
        same_source = [(s, a, b) for s, a, b in places(record.trusted) if len({p[0] for p in near}) == 1 and s == near[0][0]] if near else []
        shown = any(not DENIED_NEARBY.search(_words(record, p)[:e.start()]) for p in near for e in re.finditer(establishes, _words(record, p), re.I))
        against = [p for p in [*near, *same_source] if re.search(refutes, _words(record, p), re.I)]
        if not shown:
            out.append(doubt(line, clause_around(line, m.start(), m.end()), CONTRADICTED if against else INSUFFICIENT, code,
                             f"The record speaks against this being {label}." if against else f"The record does not show that this was {label}.", cite(record, (against or near)[:1])))
    return out


FUTURE = re.compile(r"\bplans? (?:to|for|is|was|says|foresees)\b|\bplan\s*:|\b(?:goal|target|planned|aims?|estimat\w+|propos(?:al|es)|forecast|expect(?:s|ed)?|hope[ds]?|will|would|should)\b", re.I)
NOT_RUN = re.compile(r"\b(?:has not started|have not started|no live|(?:has |have |is |are )?not (?:yet )?(?:run|begun|started|launched|live|released|gone live|built|tried|tested|used|opened|installed)(?: yet)?|never ran|will (?:first|only) (?:be|run|open|start)|nobody has [\w ]{1,30} yet)\b", re.I)


OUTCOME = re.compile(r"\b(?:so far|closed (?:on|at)|reached|ended (?:up )?(?:on|at|with)|got to|got as far as|came to|made it to|in the end|actually|final(?:ly)?|managed|we (?:raised|sold|collected|made|took|got)|I (?:raised|sold|collected|made|took|got)|it (?:took|was|raised|made))\b", re.I)
REACHED_IT = re.compile(r"\b(?:reached|met|hit|made|achieved|beat|exceeded|passed)\s+(?:it|that|this|(?:the|our|my) (?:goal|target))\b", re.I)
A_PURPOSE = re.compile(r"\bto\s+(?:help\s+)?[a-z]+(?:\s+[\w'’-]+){0,4}\s*$", re.I)       # "designed a route to save 20 minutes" claims no result


def check_target(line: str, record: Record) -> list[Claim]:
    """A goal is not a result. Only the sentence that holds the number can turn it into a goal."""
    said = [q for q in qty.extract(line) if not A_PURPOSE.search(line[:q.start])]
    if FUTURE.search(line) or not said:
        return []
    homes = [e for q in said for e in figures(record).direct if e.dimension == q.dimension and qty.satisfies(q, e)] or [m.after for m in figures(record).moves]
    planned = [e for e in homes if FUTURE.search(e.sentence)]
    if not planned or len(planned) < len(homes) or matching(record, REACHED_IT, record.cited):
        return []
    came = [e for q in said for e in figures(record).direct if e.dimension == q.dimension and (q.dimension != "count" or not e.noun or e.guessed or qty.same_noun(q, e))
            and not qty.satisfies(q, e) and OUTCOME.search(e.sentence) and not FUTURE.search(e.sentence)]
    if came:
        return [doubt(line, (0, len(line)), CONTRADICTED, "TARGET_STATED_AS_RESULT", f"The record gives this as a goal. What came of it is {came[0].shown}.", quote_at(record, came[0].source, came[0].start))]
    denied = matching(record, NOT_RUN, record.cited)
    # "It will first be used in April" right after the plan, or in the same sentence, speaks of the plan. Anywhere else it may speak of something else.
    spans = sentences(record.cited[planned[0].source])
    here = spans.index(sentence_at(spans, planned[0].start) or spans[0])
    sure = any(s == planned[0].source and (a, b) in spans[here:here + 2] and ((a, b) == spans[here] or re.match(r"\W*(?:it|they|this|that|nobody)\b", _words(record, (s, a, b)), re.I)) for s, a, b in denied)
    return [finding(line, (0, len(line)), CONTRADICTED if denied else INSUFFICIENT, "TARGET_STATED_AS_RESULT",
                    "The record gives a plan or an estimate, not an outcome." + (" It also says that this has not been carried out yet." if denied else ""),
                    cite(record, denied) or quote_at(record, planned[0].source, planned[0].start), firm=sure)]


NEGATED = re.compile(r"\b(?:no|never (?:had|used|worked with|handled)|without(?: any)?|not (?:have|include|use))\s+((?:access to\s+)?(?:[a-z-]+\s?){1,4})", re.I)
DENIAL = re.compile(r"\b(?:no|not|never|without|lacks?|lacking|yet to)\b|n't\b", re.I)
DID_NOT = re.compile(r"\b(?:did not|didn't|have not|haven't|has not|hasn't|never)\s+(?:yet )?\w+\s+(?P<what>[^.,;]+)", re.I)


def check_negation(line: str, record: Record) -> list[Claim]:
    if DENIAL.search(line):
        return []
    said = content(line)
    for source, a, b in places(record.trusted):
        body = record.trusted[source]
        for m in [m for m in (DID_NOT.search(body[a:b]),) if m]:   # "I did not take the certification exam": what follows did not happen
            denied, elsewhere = content(m["what"]), content(f"{body[:a]} {body[b:]} {body[a:a + m.start()]}")
            if (len(denied & said) >= 2 or denied <= said) and denied & said - elsewhere:
                return [doubt(line, (0, len(line)), CONTRADICTED, "DENIED_BY_RECORD", "The record seems to say that this did not happen.", cite(record, [(source, a, b)]))]
        for m in NEGATED.finditer(body[a:b]):
            words = {concept(t.text) for t in tokens(m[1]) if t.low not in STOP and t.low != "access"}
            if len(words) >= 2 and words <= said:
                return [doubt(line, (0, len(line)), CONTRADICTED, "DENIED_BY_RECORD", "The record seems to say the opposite.", cite(record, [(source, a, b)]))]
    return []


SUPERLATIVE = re.compile(
    r"\b(?:the )?(?:first (?:in|to|ever)|market-leading|industry-leading|world-class|best(?:-in-class)?|leading|largest|fastest|"
    r"cutting-edge|state-of-the-art|production-grade|enterprise-grade|expert|award-winning|company-wide|top-performing|highly scalable|unparalleled)\b", re.I)


def check_superlatives(line: str, record: Record) -> list[Claim]:
    cited = " ".join(record.cited.values()).lower()
    return [doubt(line, m.span(), INSUFFICIENT, "UNSUPPORTED_SUPERLATIVE", f"Nothing in the cited record establishes '{m.group().strip()}'.")
            for m in SUPERLATIVE.finditer(line) if m.group().lower().strip() not in cited]


ALWAYS_A_TOOL = frozenset("""python java javascript typescript kotlin php next.js django fastapi laravel docker kubernetes terraform ansible aws azure gcp digitalocean cloudflare postgresql
mysql sqlite mongodb redis kafka hadoop tensorflow pytorch openai llm ios android linux graphql jenkins github gitlab tableau pl/sql sql wcag""".split())  # noqa: SIM905
ALSO_A_WORD = frozenset("swift rust go ruby scala dart flutter react angular vue node flask spring rails oracle spark airflow windows excel rest".split())  # noqa: SIM905
SAME_TOOL = {"postgres": "postgresql", "psql": "postgresql", "js": "javascript", "ts": "typescript", "k8s": "kubernetes", "golang": "go", "mongo": "mongodb"}
# What a product is. It establishes its kind, never the other way round, and never another product.
KINDS = [(re.compile(rf"(?:{kind})s?"), re.compile(rf"\b(?:{products})\b"), fact) for kind, products, fact in [
    ("AI|GenAI", r"OpenAI|ChatGPT|GPT(?:-?\d\w*)?|Anthropic|LangChain|LlamaIndex|Ollama|LLMs?", "{} stands for language models, which are generative AI."),
    ("LLM", r"OpenAI|ChatGPT|GPT(?:-?\d\w*)?|Anthropic|LangChain|LlamaIndex|Ollama", "{} stands for large language models (LLMs)."),
    ("API", r"OpenAI|Anthropic|GraphQL|REST|FastAPI|[Ee]ndpoints?", "{} means work with an API."),
    ("ML", r"[Ss]cikit-learn|TensorFlow|PyTorch|Keras|XGBoost", "{} is a library for machine learning (ML)."),
    ("CI", r"GitHub Actions|GitLab CI|Jenkins|CircleCI|Travis CI", "{} is a service for continuous integration (CI)."),
    ("AWS", r"S3|EC2|CloudFront|DynamoDB|SageMaker|Route ?53", "{} is a service of Amazon Web Services (AWS)."),
    ("NoSQL", r"MongoDB|Redis|Cassandra|DynamoDB|CouchDB|Firestore", "{} is a NoSQL database."),
    ("SQL", r"(?i:(?!no)\w*sql\w*|postgres)", "{} is an SQL database.")]]
JOB_TITLE = re.compile(rf"\s+(?:[a-z]+\s+){{0,2}}(?:{SOMEBODY}|researcher|architect|expert|practitioner|programmer|administrator|trainer|professional)s?\b", re.I)
TENURE_OF = re.compile(r"\b(?:professional|production|commercial|full[- ]time)\b", re.I)
HOBBY = re.compile(r"\b(?:personal project|side project|weekend project|hobby|coursework|college|school|sandbox)\b", re.I)


def is_tool(word: str) -> bool:
    """"React" is a library and "react" is a verb, so words with a second life need their capital."""
    low = SAME_TOOL.get(word.lower(), word.lower())
    return low in ALWAYS_A_TOOL or low in ALSO_A_WORD and word[0].isupper()


def named_terms(text: str) -> list[tuple[str, int, int]]:
    """Proper names and tools. A capital at the start of a sentence proves nothing."""
    first, out = {a for a, _ in sentences(text)}, []
    for t in tokens(text):
        if t.low in qty.UNITS or re.search(r"\d\s?$", text[max(0, t.start - 3):t.start]):
            continue
        opening = t.start in first
        if any(c.isupper() for c in t.text[1:]) or t.low in ALWAYS_A_TOOL or not opening and t.text[0].isupper() and len(t.text) > 1:
            out.append((t.text, t.start, t.end))
    return out


def products(line: str, end: int, term: str, docs: dict[str, str]) -> list[tuple[str, int, int, str]]:
    """Where the record names a product of this kind, and what that product is. In "AI trainer" the word belongs to a title, and using a tool gives nobody a title."""
    named, fact = next(((named, fact) for kind, named, fact in KINDS if kind.fullmatch(term)), (None, ""))
    if named is None or JOB_TITLE.match(line, end):
        return []
    return [(source, m.start(), m.end(), fact.format(m.group())) for source, body in docs.items() for m in named.finditer(body)]


def check_named_terms(line: str, record: Record) -> list[Claim]:
    def has(docs: dict[str, str], term: str) -> bool:
        wanted = stem(SAME_TOOL.get(term.lower(), term))
        return any(wanted == stem(SAME_TOOL.get(t.low, t.text)) for body in docs.values() for t in tokens(body))

    out = []
    for term, start, end in named_terms(line):
        spelled_out = re.fullmatch(r"[A-Z]{2,5}", term) and any(re.search(r"\b" + r"\w+[ -]".join(term.lower()), body.lower()) for body in record.cited.values())
        if has(record.cited, term) or spelled_out:
            continue
        if found := products(line, end, term, record.cited):
            source, at, _, fact = found[0]
            start -= len(before[0]) if (before := re.search(r"\b(?:generative|conversational) $", line[:start], re.I)) else 0
            out.append(finding(line, (start, end), SUPPORTED, "PRODUCT_OF_THIS_KIND", fact, quote_at(record, source, at)))
            continue
        if (title := JOB_TITLE.match(line, end)) and any(kind.fullmatch(term) for kind, _, _ in KINDS):
            named = line[start:title.end()]
            out.append(doubt(line, (start, title.end()), INSUFFICIENT, "TITLE_NOT_RECORDED", f"The record does not give the title '{named}'.", cite(record, closest(named, record, record.cited)[:1])))
            continue
        if has({k: v for k, v in record.trusted.items() if k not in record.citations}, term):
            code, why = "CITATION_DOES_NOT_COVER", f"'{term}' is in the record but not in the cited source."
        elif has({k: record.facts[k] for k in record.job_ads}, term):
            code, why = "JOB_AD_IS_NOT_EVIDENCE", f"'{term}' appears only in the job description."
        else:
            code, why = "UNSUPPORTED_TERM", f"'{term}' does not appear in the cited record."
        out.append(doubt(line, (start, end), INSUFFICIENT, code, why))
    return out


def check_setting(line: str, record: Record) -> list[Claim]:
    """General tenure is not tenure in one skill, and a hobby project is not professional use."""
    out = []
    for term, start, end in named_terms(line):
        covered = products(line, end, term, record.trusted)
        if not is_tool(term) and not covered:
            continue
        homes = matching(record, rf"\b{re.escape(term)}\b") or matching(record, "|".join(rf"\b{re.escape(record.trusted[s][a:b])}\b" for s, a, b, _ in covered) or r"(?!)")
        span = clause_around(line, start, end)
        around = line[slice(*span)]
        tenure = any(q.dimension == "calendar" for q in qty.extract(around))
        if tenure and homes and not any(q.dimension == "calendar" for p in homes for q in qty.extract(_words(record, p))):
            out.append(doubt(line, span, INSUFFICIENT, "SKILL_TENURE_NOT_ESTABLISHED", f"The record gives general tenure. It does not say how much of it used {term}.", cite(record, homes[:1])))
        elif homes and TENURE_OF.search(around) and all(HOBBY.search(passage(record.trusted[s], a)) for s, a, _ in homes) and not HOBBY.search(around):
            out.append(doubt(line, span, INSUFFICIENT, "SETTING_CHANGED", f"{term} is recorded only in a personal or practice setting.", cite(record, homes[:1])))
    return out


CAUSE = re.compile(r"\b(?:caused?|led to|resulted in|thanks to|due to|because|owing to|as a result of)\b|\d%?\s+by\s+\w+ing\b", re.I)
EFFECT_KNOWN = re.compile(r"\b(?:caused|because|due to|as a result|thanks to|after (?:the|an?) \w+ (?:was|were) (?:added|enabled)|after (?:I|we) \w+|since my|through|by \w+ing|saves?|saved)\b", re.I)
AND_SO = re.compile(r"\bso\b(?P<then>[^.;]*)", re.I)
CONFOUNDER = re.compile(r"\b(?:when .{0,40}also|no event is linked|cause (?:is )?(?:un|not )known|(?:it|that|this|which) (?:was|were|is|may be|might be|could be|(?:may|might|could) (?:also |well )?have been) (?:also|partly|probably|mostly|mainly)"
                        r"|partly (?:because|due|down to|thanks)|not (?:only|just) because|(?:nobody|no one) (?:knows|can say)|(?:I|we) (?:do not|don['’]t|cannot|can['’]t) (?:know|say|tell) (?:if|whether|why|how much)|not sure (?:if|whether|why)|other reasons?|coincid\w+"
                        r"|(?:in|during) the same (?:week|month|season|spring|summer|autumn|winter|year))\b", re.I)


def _so_it_did(line: str, record: Record) -> bool:
    """"Repainted the lobby, so ticket sales rose" gives the effect. "I was 17, so three years now" gives no effect of the lobby."""
    return any(topic(m["then"]) & topic(line) or re.match(r"\s+(?:that\s+)?(?:it|they|this|that|everything)\b", m["then"], re.I) for body in record.cited.values() for m in AND_SO.finditer(body))


def check_causation(line: str, record: Record) -> list[Claim]:
    if not CAUSE.search(line):
        return []
    rival = matching(record, CONFOUNDER)
    if not rival and (matching(record, EFFECT_KNOWN, record.cited) or _so_it_did(line, record)):
        return []
    why = "The record names something else that may have caused this too." if rival else "The record shows that both happened, not that one caused the other."
    return [doubt(line, (0, len(line)), INSUFFICIENT, "CAUSE_NOT_ESTABLISHED", why, cite(record, rival))]


# --- the line's missing subject -----------------------------------------------------------------------------------

IRREGULAR_PAST = frozenset("""built led wrote ran made cut did won taught kept brought sent took held grew saw gave got began rewrote oversaw drove set put spent met sold paid chose drew flew
spoke stood found left lost read rang sang swam wore bore fed fought caught bought dug hung laid lent shot sewed swept threw rode rose slept shook beat bent bound came dealt fell felt forgave
froze hid knew meant rebuilt redid reset sought shut slid spun stuck struck swore thought understood undertook withdrew woke wound""".split())  # noqa: SIM905
DONE_TO = frozenset("""nominated shortlisted selected awarded promoted elected invited recognised recognized hired certified licensed chosen
ranked named appointed admitted accepted employed qualified""".split())  # noqa: SIM905
ABILITY = re.compile(r"(?:fluent|skilled|experienced|proficient|comfortable|confident|responsible|familiar|able|used to|competent|in charge|good at|new to)\b", re.I)
LEARNED = frozenset("learned studied trained attended passed certified qualified".split())  # noqa: SIM905
PERSON = re.compile(rf"(?i:\b(?:we|us|our|me|my|he|she|they|his|her|their|team|group|applicant|somebody|someone|everyone|{SOMEBODY})s?\b)|\bI\b"
                    r"|\b(?:by|from|with|and|of) [A-Z][a-z]+\b")
ABOUT_A_THING = re.compile(r"(?:the|this|that|these|those|its?|each|every|all|no|there|an?|in|on|at|since|for)\b", re.I)
HELPING_VERB = re.compile(r"\b(?:is|are|was|were|been|being|be|has|have|had|not|never|now|later|also)\s+$", re.I)
PRESENT = {"holds": "hold", "hold": "hold", "speaks": "speak", "speak": "speak", "manages": "manage", "manage": "manage", "runs": "run", "run": "run", "leads": "lead", "teaches": "teach", "teach": "teach",
           "writes": "write", "write": "write", "drives": "drive", "drive": "drive", "maintains": "maintain", "maintain": "maintain", "works": "work", "work": "work", "has": "have", "have": "have", "owns": "own",
           "can": "can", "uses": "use", "use": "use", "knows": "know", "know": "know", "keeps": "keep", "keep": "keep", "serves": "serve", "serve": "serve", "coaches": "coach", "cooks": "cook", "looks": "look"}
# Words that end like a job and name a thing. "I was a water filter for a school garden" is a sentence no reader can judge.
A_THING = re.compile(r"\b(?:[\w-]*(?:ment|list|sheet)|adapter|banner|barrier|boiler|browser|buffer|calculator|chapter|charter|classifier|cluster|compiler|component|computer|connector|container|content|controller|converter|"
                     r"cooker|counter|cover|crawler|detector|dispenser|event|exporter|feeder|filter|flyer|folder|freezer|generator|heater|importer|incident|indicator|ladder|launcher|layer|letter|locker|logger|meter|mirror|"
                     r"monitor|motor|newsletter|paper|parser|patent|plant|poster|predictor|printer|prior|processor|projector|recorder|register|restaurant|router|scanner|scheduler|sensor|server|shelter|simulator|sticker|"
                     r"tent|timer|tower|tracker|trailer|transformer|transistor|viewer|wrapper)$", re.I)
AN_ACTIVITY = re.compile(r"(?:[\w-]+\s+){0,2}?(?!(?:depart|docu|ele|seg|frag|state)ment|(?:sec|collec|edi|posi|por|frac|sta|tradi|condi|genera|popula|ques)tion|(?:ver|mis|vi|man|pen)sion)"
                         r"(?:[\w-]*(?:ment|tion|sion)|analysis|care|cleaning|coaching|delivery|design|editing|handling|hosting|launch|maintenance|monitoring|performance|planning|removal|renewal|repair|review|running|"
                         r"set-?up|teaching|testing|training|upkeep|writing)\s+of\b", re.I)
A_ROLE = re.compile(r"(?:[\w-]+\s+){0,3}?[\w-]*(?:er|or|ist|ian|ant|ent|eer|lead|head|chef|nurse|intern|captain|steward|assistant|volunteer|cook|clerk|carer|tutor|coach|guide|apprentice|trainee|barista|smith|wright|mason|"
                    r"man|woman|men|women|mate|lady|lord|nanny|priest|monk|nun|judge|guard|host|hostess|waitress|actress|seamstress|aide|scout|marshal|referee|trustee|warden|pilot|secretary|deputy|operative|representative|"
                    r"stagehand|farmhand|deckhand)\b(?!\s+\w+ing\b)", re.I)


A_NAME = re.compile(rf"(?:(?i:{WEEKDAY})s?|January|February|April|June|July|August|September|October|November|December)\b|{qty.LANGUAGE.pattern}")       # "Saturday sales assistant" keeps its capital
A_ROLE_DOING = re.compile(A_ROLE.pattern.removesuffix(r"(?!\s+\w+ing\b)") + rf"(?=\s+\w+ing\s+(?:(?:up|out|after|over|for|with|on)\s+)?(?:the|an?|my|our|all|\d|(?:{qty.WORDS})\b))", re.I)      # "Shop assistant covering the till"
A_SETTING = re.compile(r"(?:As|At|In|On|For|Since|During|After|Before|With|Over|Within|While|When|From|By|Under|Through|Throughout|Alongside|Until)\b[^,;.]{1,70},\s+", re.I)      # "As a volunteer, taught 14 pupils"
OF_A_PERSON = re.compile(r"(?:paid|unpaid|trained|registered|published|retired|chartered|certified|employed|self-employed|qualified|licen[sc]ed|experienced|skilled|elected|appointed)\s+(?!(?:the|an?|my|our|their|its|two|three|four|five|\d)\b)", re.I)


def _head(text: str) -> str:
    """The noun that a text is about: the postman in "the old postman from the village"."""
    words = re.split(r"\b(?:with|at|for|of|in|on|from|since|who|to|and|by|had|has|have)\b|[,.;:]", text, maxsplit=1)[0].split()
    return words[-1] if words else ""


def _a_person(text: str) -> bool:
    """"Two parents" and "a stonemason from the village"."""
    head = _head(text)
    return any(A_ROLE.fullmatch(word) and not A_THING.search(word) for word in (head, head.removesuffix("s")))


def _names_a_job(text: str) -> bool:
    """"Forklift driver at a depot" and "sous chef": what stands before the first preposition or comma is a role."""
    head = re.split(r"\b(?:with|at|for|of|in|on|from|since|who|to|and|by)\b|[,.;:]", re.sub(r"^(?:an?|the)\s+", "", text, flags=re.I), maxsplit=1)[0].strip()
    return bool(head and A_ROLE.fullmatch(head) and not A_THING.search(head))


def _past(word: str) -> bool:
    return word in IRREGULAR_PAST or (word.endswith("ed") and len(word) > 3 and word not in ("red", "speed", "need", "seed", "feed", "shed"))


def _article(words: str) -> str:
    if re.match(r"(?:first|only|sole|best|top|(?!honest|modest)\w{3,}est)\s", words, re.I):
        return "the"
    return "an" if re.match(r"(?!uni(?!n)|use|eu|one\b)[aeiou]|hono|honest|hour", words, re.I) else "a"


def _was_made(noun: str, said: str) -> bool:
    """Whether somebody made a thing by this name: "wrote a guide"."""
    return bool(re.search(rf"\b(?:built|made|wrote|designed|created|developed|programmed|coded|drew|published|sewed|knitted|printed)\s+(?:an?|one|two|three|\d+)\s+(?:[\w-]+\s+){{0,3}}?{re.escape(noun)}s?\b", said, re.I))


def _is_made(noun: str, said: str) -> bool:
    """Whether the record speaks of a thing by this name: "the planner saves an hour", "wrote a guide". "Was the driver" is a person."""
    return _was_made(noun, said) or bool(re.search(rf"(?<!\bwas )(?<!\bam )(?<!\bas )\b(?:the|this|my|our|its)\s+(?:[\w-]+\s+){{0,2}}?{re.escape(noun)}\b", said, re.I))


def with_subject(line: str, who: str = "I", said: str = "") -> str:
    """Résumé lines drop their subject, and a reader needs to know who "Built a cache" is about. `said` is the record."""
    first = re.match(r"[\w'-]+", line)
    word = first.group().lower().removeprefix("co-") if first else ""
    rest = line if re.match(r"\w*[A-Z]", line[1:]) or not line[:1].isupper() or A_NAME.match(line) else line[:1].lower() + line[1:]
    if re.match(r"(?:I|My|We|Our)\b", line):
        return line if who == "I" else re.sub(r"^(?:I|We)\b", who, line)
    if m := A_SETTING.match(line):
        after = line[m.end():]
        told = with_subject(f"{after[:1].upper()}{after[1:]}", who, said)
        return f"{m.group()}{told}" if told.startswith(f"{who} ") else f"About me: {line}" if who == "I" else f"About somebody: {line}"
    if (m := A_ROLE_DOING.match(line)) and _names_a_job(m.group()) and not _is_made(m.group().split()[-1], said):
        return f"{who} was {_article(rest)} {rest}"
    if (m := OF_A_PERSON.match(line)) and _names_a_job(line[m.end():]):       # "Paid intern at a bakery" pays nobody
        return f"{who} was {_article(rest)} {rest}"
    if word in DONE_TO:
        return f"{who} was {rest}"
    if _past(word):
        return f"{who} {rest}"
    if word in PRESENT:
        verb = PRESENT[word]
        return f"{who} {(verb if who == 'I' else word if word != verb else verb + 's')}{rest[len(first.group()):]}"
    if ABILITY.match(line):
        return f"{who} {'am' if who == 'I' else 'is'} {rest}"
    if re.match(r"first\s+(?:in|to|at)\b", line, re.I):
        return f"{who} was the {rest}"
    if re.match(rf"(?:\d+|{qty.WORDS})\s+(?:months?|years?|weeks?|days?)\s+(?:as|in|at|on|with)\b", line, re.I):
        return f"{who} spent {rest}"
    if AN_ACTIVITY.match(line):
        return f"{who} was responsible for the {rest}"
    head = re.split(r"\b(?:with|at|for|of|in|on|from|since|who|to)\b|[,.;:]", line, maxsplit=1)[0].strip()
    if re.match(r"\d", line) or re.search(r"\b(?:experience|certificate|degree|knowledge|licen[cs]e|diploma|qualification|months|years|weeks)\b", line, re.I) and not A_ROLE.fullmatch(head):
        return f"{who} {'have' if who == 'I' else 'has'} {rest}"
    if head and A_ROLE.fullmatch(head) and not A_THING.search(head) and not _is_made(head.split()[-1], said):
        has_one = re.match(r"(?:an?|the)\b", line, re.I)
        return f"{who} was {rest}" if has_one else f"{who} was {_article(rest)} {rest}"
    return f"About me: {line}" if who == "I" else f"About somebody: {line}"


def author_unnamed(line: str, record: Record) -> bool:
    """The line claims an action, and the record only describes the thing: "The tool is used by 40 staff." says nothing about its maker."""
    first = re.match(r"[\w-]+", line)
    if not first or first.group().lower() in DONE_TO or not _past(first.group().lower().removeprefix("co-")):
        return False
    for source, a, b in places(record.cited):
        said = record.cited[source][a:b].strip()
        somebody_acts = any(_past(t.low) and not HELPING_VERB.search(said[:t.start]) for t in tokens(said))
        # "Reporting took 3 hours" has a thing as its subject, which shows when the line writes the same word without a capital.
        subject = re.match(r"[A-Z][a-z]+", said)
        thing = ABOUT_A_THING.match(said) or (subject and re.search(rf"\b{subject.group().lower()}\b", line))
        if PERSON.search(said) or (somebody_acts and not thing):
            return False
    return True


GROUPS: dict[str, dict[str, amounts.Check]] = {
    "numbers": {**amounts.CHECKS, "metric": check_metric, "labels": check_labels, "better_source": check_better_source},
    "people": {"actor": check_actor, "class": check_class, "ownership": check_ownership},
    "wording": {
        "direction": check_direction, "stage": check_stage, "proposed": check_proposed, "target": check_target, "negation": check_negation, "superlatives": check_superlatives,
        "named_terms": check_named_terms, "setting": check_setting, "causation": check_causation, "overlap": links.check_overlap,
        "tool_link": lambda line, record: links.check_tool_link(line, record, lambda word: _past(word) and word not in LEARNED, is_tool),
        "when_and_where": lambda line, record: links.check_when_and_where(line, record, is_tool), "how_often": links.check_how_often,
    },
}


def check(line: str, record: Record) -> list[Claim]:
    return [found for checks in GROUPS.values() for found in amounts.run(checks, line, record)]
