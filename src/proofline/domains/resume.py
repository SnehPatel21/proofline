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

from .. import quantity as qty
from ..evidence import Record
from ..model import CONTRADICTED, INSUFFICIENT, Claim, Quote
from ..text import STOP, clause_around, concept, content, sentence_at, sentences, stem, tokens
from . import amounts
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
        if q.dimension != "count" or not q.is_point:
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
OTHER_LEAD = re.compile(r"\b(?:sole |only |project |team )?(?:lead|leader|manager|head|director)\b|\bled by\b", re.I)
MYSELF = re.compile(r"\b(?:I|me|my|myself|mine)\b|\bthe applicant\b")
NAMED_PERSON = re.compile(r"\b(?!(?:The|This|That|These|Those|My|Our|His|Her|Their|In|On|At|For|From|With|After|Before|When|While|During|As|We|It|I)\b)[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b")
SOLE = re.compile(r"\b(?:single[- ]handed(?:ly)?|on my own|sole(?:ly)?|alone|independently|personally|by myself|entirely myself)\b", re.I)
SHARED = re.compile(r"\b(?:pair[- ]programmed|together with|with a colleague|alongside (?:[A-Z]|an? |two |three |my colleague)|co-?(?:wrote|built|authored)|jointly|[A-Z]\w+ and I|I and [A-Z]\w+)\b", re.I)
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


MADE = {concept(w) for w in ["build", "design", "lead", "manage", "fix", "add", "train", "translate", "organise", "organize", "present", "test", "deploy", "migrate", "set"]}
SOMEBODY = (r"intern|manager|colleague|professor|lecturer|supervisor|engineer|developer|designer|contractor|consultant|vendor|agency|supplier|founder|"
            r"director|friend|classmate|teammate|student|volunteer|lead|analyst|architect|"
            r"artist|scientist|specialist|technician|librarian|teacher|coach|assistant|coordinator|editor|writer|photographer|freelancer")
OTHER_PERSON = re.compile(
    rf"^(?:(?:The|A|An|My|Our|Another|One)\s+(?:[\w-]+\s+){{0,3}}?(?:{SOMEBODY})s?(?:\s+(?:before me|there|alone))?|"
    r"(?!(?:I|We|It|This|That|My|Our|The|These|Those|There|In|On|At|For|After|Before|When|While|During|As)\b)[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?|IT|He|She|They)"
    r"\s+(?:had |has |have |then |later |only )?(?P<verb>[a-z]+)\b(?P<rest>.*)", re.S)
BY_OTHER = re.compile(rf"\b(?P<verb>written|built|designed|created|made|developed|done|led|run)\s+by\s+(?!me\b|us\b)(?:my |the |our |an? )?(?:[\w-]+\s+){{0,2}}?(?:{SOMEBODY}|[A-Z][a-z]+)")


def _object_after(text: str) -> set[str]:
    """The thing a verb acts on: the words up to the first preposition, comma or joining word."""
    head = re.split(r"[,.;:()]|\b(?:with|in|for|to|that|which|using|on|from|at|by|and|of|after|into|as|so)\b", text, maxsplit=1)[0]
    return {concept(t.text) for t in tokens(head) if t.low not in STOP and not t.text[0].isdigit()}


def check_actor(line: str, record: Record) -> list[Claim]:
    """Work the record credits to somebody else: the same action on the same object."""
    named = {stem(t.text) for t in tokens(line)}
    others: list[tuple[str, set[str], Place]] = []
    own: list[tuple[str, set[str]]] = []
    for source, a, b in places(record.trusted):
        said = record.trusted[source][a:b]
        m = None if source in record.letters else OTHER_PERSON.match(said)   # in a reference, the person named is the applicant
        if m and concept(m["verb"]) in MADE and stem(said.split()[0]) not in named:
            others.append((concept(m["verb"]), _object_after(m["rest"]), (source, a, b)))
            continue
        if m := BY_OTHER.search(said):
            others.append((concept(m["verb"]), content(said[:m.start()]), (source, a, b)))
        own += [(concept(t.text), _object_after(said[t.end:])) for t in tokens(said) if concept(t.text) in MADE]
    out = []
    for start, end in _clauses(line) if others else ():
        verb = next((t for t in tokens(line[start:end]) if concept(t.text) in MADE), None)
        # "Built a dashboard and its backend" carries the verb over to the second object.
        action = concept(verb.text) if verb else next((concept(t.text) for t in tokens(line[:start]) if concept(t.text) in MADE), "")
        thing = _object_after(line[start + verb.end:end] if verb else line[start:end])
        mine = any(action == v and thing & o for v, o in own)
        theirs = next((place for done, item, place in others if done == action and thing & item), None)
        if action and theirs and not mine and not re.search(r"\bby\s+[A-Z]|\bexisting\b", line[start:end]):
            out.append(doubt(line, (start, end), CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", "The record seems to credit this to somebody else.", cite(record, [theirs])))
    return out


JOB = r"(?:work|roles?|positions?|jobs?|posts?|placements?|intern\w*|employment|experience|contracts?|apprentice\w*|trainee\w*)"
CLASS = {
    "full-time": r"\bfull[- ]time\b",
    # "Paid the club's bills" and "and paid suppliers" are things somebody did with money, not a kind of job.
    "paid": rf"\bsalaried\b|\bemployed\b|\bpaid\s+(?!(?:the|an?|my|our|their|his|her|its|each|every|all)\b)(?:[\w-]+\s+){{0,2}}{JOB}\b|(?<!^)(?<!\band )(?<!\bor )(?<!\bI )(?<!\bwe )(?<!, )(?<!\. )\bpaid\b(?!\s+(?:ads?|advert\w*|media|search|social|campaigns?|marketing|traffic|subscri\w*|plans?|for|the|by|in|to|holiday|leave)\b)",
    "part-time": r"\bpart[- ]time\b", "internship": r"\bintern(?:ship|ing|s|ed)?\b", "freelance": r"\bfreelanc\w*|\bself[- ]employed\b", "volunteer": r"\bvolunt\w*|\bunpaid\b",
}
EXCLUDES = {"full-time": {"part-time", "volunteer", "internship"}, "paid": {"volunteer"}}


def classes(text: str) -> set[str]:
    return {name for name, pattern in CLASS.items() if re.search(pattern, text, re.I)} - ({"paid"} if re.search(r"\b(?:self[- ]employed|unpaid|not paid)\b", text, re.I) else set())


def check_class(line: str, record: Record) -> list[Claim]:
    """Paid, part-time, volunteer and intern work are different claims."""
    said, near = classes(line), closest(line, record, record.cited)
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


def check_direction(line: str, record: Record) -> list[Claim]:
    there = [(c, d, source, s, e) for source, body in record.cited.items() for c, d, s, e in _directions(body)]
    for a, b, start, end in _directions(line):
        back = next((x for x in there if (x[1], x[0]) == (a, b)), None)
        if back and not any(x[:2] == (a, b) for x in there):
            return [doubt(line, (start, end), CONTRADICTED, "DIRECTION_REVERSED", f"The record says from {back[0]} to {back[1]}.", [Quote.take(record.evidence, *back[2:])])]
    return []


# claim wording, wording that rules it out, wording that would establish it, reason code, label
STAGES: list[tuple[str, str, str, str, str]] = [
    (r"\bmerged\b|\baccepted into\b", r"\bawaiting review\b|\bnot (?:been )?merged\b|\bstill open\b|\bclosed without\b|\brejected\b",
     r"\bmerged\b|\baccepted\b", "NOT_MERGED", "merged"),
    (r"\bto production\b|(?<!\ba )(?<!work )(?<!worked )\bin production\b(?! (?:at|of)\b)|\blive users?\b|\bto live\b", r"\bsandbox\b|\bnotebook\b|\bcancelled\b|\bnever (?:deployed|shipped|released|left)\b|\bstaging\b|\bprototype only\b",
     r"\bproduction\b|\blive\b", "NOT_IN_PRODUCTION", "in production"),
    (r"\b(?:holds?|earned|completed|graduated)\b.{0,30}\b(?:degree|master|bachelor|diploma)", r"\bexpected completion\b|\benrolled\b|\bin progress\b",
     r"\b(?:awarded|graduated|completed|conferred)\b", "NOT_COMPLETED", "completed"),
    (r"\bwon\b(?! (?:back|over|round|the (?:contract|business|client|trust|support)|new)\b)|\bwinner\b|\baward-winning\b", r"\bwent to another\b|\banother [\w ]{1,20}(?:received|got|won)\b|\bdid not win\b|\brunner-up\b|\blost\b"
     r"|\b(?:placed|finished|came|ranked)\s+(?:2nd|3rd|[4-9]th|\d\dth|second|third|fourth|fifth)\b",
     r"\bwon\b|\bwinners?\b|\bfirst place\b|\bcame (?:first|1st)\b|\bawarded (?:to|the)\b|\bbeat\b", "AWARD_NOT_ESTABLISHED", "won"),
    (r"\b(?:completed|finished)\b(?!\s+(?:first|second|third|\d|in the top))", r"\b(?:starts?|begins?|will (?:start|begin))\s+(?:in|on|next)\b|\bhas not (?:yet )?started\b",
     r"\b(?:completed?|finish(?:ed)?|certificate|graduated|done|ended|passed)\b", "NOT_COMPLETED", "completed"),
    (r"\bpublished\b", r"\brejected\b|\bnot accepted\b", r"\bpublished\b|\baccepted\b", "NOT_PUBLISHED", "published"),
    (r"\bapp store\b|\bplay store\b", r"\bnever published\b", r"\b(?:app|play) store\b", "NOT_RELEASED", "in a store"),
    (r"\breal (?:hardware|users|devices)\b", r"\bno hardware\b|\bsimulat\w+ only\b", r"\breal\b|\bon hardware\b", "SETTING_CHANGED", "in a real setting"),
]
STAGE_WORDS = {concept(w) for w in ["production", "live", "release", "ship", "deploy", "launch", "deliver", "user", "real", "merge", "store", "app", "sandbox", "staging"]}
CODE_CHANGE = re.compile(r"\b(?:pull requests?|PRs?|patch(?:es)?|commits?|contributions?|bug ?fix(?:es)?|fix(?:es)?|branch|open[- ]source|upstream|repo(?:sitory)?)\b", re.I)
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


FUTURE = re.compile(r"\b(?:goal|target|plan(?:s|ned)?|aims?|estimat\w+|propos(?:al|es)|forecast|expect(?:s|ed)?|hope[ds]?|will|would|should)\b", re.I)
NOT_RUN = re.compile(r"\b(?:has not started|have not started|no live|(?:has |have |is |are )?not (?:yet )?(?:run|begun|started|launched|live|released|gone live|built)(?: yet)?|never ran)\b", re.I)


def check_target(line: str, record: Record) -> list[Claim]:
    """A goal is not a result. Only the sentence that holds the number can turn it into a goal."""
    said = qty.extract(line)
    if FUTURE.search(line) or not said:
        return []
    homes = [e for q in said for e in figures(record).direct if e.dimension == q.dimension and qty.satisfies(q, e)] or [m.after for m in figures(record).moves]
    planned = [e for e in homes if FUTURE.search(e.sentence)]
    if not planned or len(planned) < len(homes):
        return []
    denied = matching(record, NOT_RUN, record.cited)
    return [doubt(line, (0, len(line)), CONTRADICTED if denied else INSUFFICIENT, "TARGET_STATED_AS_RESULT",
                  "The record states a goal and says it has not been carried out." if denied else "The record gives a plan or an estimate, not an outcome.",
                  cite(record, denied) or quote_at(record, planned[0].source, planned[0].start))]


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


def check_named_terms(line: str, record: Record) -> list[Claim]:
    def has(docs: dict[str, str], term: str) -> bool:
        wanted = stem(SAME_TOOL.get(term.lower(), term))
        return any(wanted == stem(SAME_TOOL.get(t.low, t.text)) for body in docs.values() for t in tokens(body))

    out = []
    for term, start, end in named_terms(line):
        spelled_out = re.fullmatch(r"[A-Z]{2,5}", term) and any(re.search(r"\b" + r"\w+[ -]".join(term.lower()), body.lower()) for body in record.cited.values())
        if has(record.cited, term) or spelled_out or term == "SQL" and any("sql" in body.lower() for body in record.cited.values()):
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
    for term, start, end in [t for t in named_terms(line) if is_tool(t[0])]:
        homes = matching(record, rf"\b{re.escape(term)}\b")
        span = clause_around(line, start, end)
        around = line[slice(*span)]
        tenure = any(q.dimension == "calendar" for q in qty.extract(around))
        if tenure and homes and not any(q.dimension == "calendar" for p in homes for q in qty.extract(_words(record, p))):
            out.append(doubt(line, span, INSUFFICIENT, "SKILL_TENURE_NOT_ESTABLISHED", f"The record gives general tenure. It does not say how much of it used {term}.", cite(record, homes[:1])))
        elif homes and TENURE_OF.search(around) and all(HOBBY.search(passage(record.trusted[s], a)) for s, a, _ in homes) and not HOBBY.search(around):
            out.append(doubt(line, span, INSUFFICIENT, "SETTING_CHANGED", f"{term} is recorded only in a personal or practice setting.", cite(record, homes[:1])))
    return out


CAUSE = re.compile(r"\b(?:caused?|led to|resulted in|thanks to|due to|because|owing to|as a result of)\b|\d%?\s+by\s+\w+ing\b", re.I)
EFFECT_KNOWN = re.compile(r"\b(?:caused|because|due to|as a result|thanks to|after (?:the|an?) \w+ (?:was|were) (?:added|enabled)|after (?:I|we) \w+|since my|through|by \w+ing|saves?|saved|so)\b", re.I)
CONFOUNDER = re.compile(r"\b(?:when .{0,40}also|no event is linked|cause (?:is )?(?:un|not )known)\b", re.I)


def check_causation(line: str, record: Record) -> list[Claim]:
    if not CAUSE.search(line):
        return []
    rival = matching(record, CONFOUNDER)
    if not rival and matching(record, EFFECT_KNOWN, record.cited):
        return []
    return [doubt(line, (0, len(line)), INSUFFICIENT, "CAUSE_NOT_ESTABLISHED", "The record shows that both happened, not that one caused the other.", cite(record, rival))]


# --- the line's missing subject -----------------------------------------------------------------------------------

IRREGULAR_PAST = frozenset("""built led wrote ran made cut did won taught kept brought sent took held grew saw gave got began rewrote oversaw drove set put spent met sold paid chose drew flew
spoke stood found left lost read rang sang swam wore bore fed fought caught bought dug hung laid lent shot sewed swept threw rode rose slept shook beat bent bound came dealt fell felt forgave
froze hid knew meant rebuilt redid reset sought shut slid spun stuck struck swore thought understood undertook withdrew woke wound""".split())  # noqa: SIM905
DONE_TO = frozenset("""nominated shortlisted selected awarded promoted elected invited recognised recognized hired certified licensed chosen
ranked named appointed admitted accepted employed qualified""".split())  # noqa: SIM905
ABILITY = re.compile(r"(?:fluent|skilled|experienced|proficient|comfortable|confident|responsible|familiar|able|used to|competent|in charge|good at|new to)\b", re.I)
PERSON = re.compile(rf"(?i:\b(?:we|us|our|me|my|he|she|they|his|her|their|team|group|applicant|somebody|someone|everyone|{SOMEBODY})s?\b)|\bI\b"
                    r"|\b(?:by|from|with|and|of) [A-Z][a-z]+\b")
ABOUT_A_THING = re.compile(r"(?:the|this|that|these|those|its?|each|every|all|no|there|an?|in|on|at|since|for)\b", re.I)
HELPING_VERB = re.compile(r"\b(?:is|are|was|were|been|being|be|has|have|had|not|never|now|later|also)\s+$", re.I)
PRESENT = {"holds": "hold", "hold": "hold", "speaks": "speak", "speak": "speak", "manages": "manage", "manage": "manage", "runs": "run", "run": "run", "leads": "lead", "teaches": "teach", "teach": "teach",
           "writes": "write", "write": "write", "drives": "drive", "drive": "drive", "maintains": "maintain", "maintain": "maintain", "works": "work", "work": "work", "has": "have", "have": "have", "owns": "own",
           "can": "can", "uses": "use", "use": "use", "knows": "know", "know": "know", "keeps": "keep", "keep": "keep", "serves": "serve", "serve": "serve", "coaches": "coach", "cooks": "cook", "looks": "look"}
A_ROLE = re.compile(r"(?:[\w-]+\s+){0,3}?[\w-]*(?:er|or|ist|ian|ant|ent|eer|lead|head|chef|nurse|intern|captain|steward|assistant|volunteer|cook|clerk|carer|tutor|coach|guide|apprentice|trainee|barista)\b(?!\s+\w+ing\b)", re.I)


def _past(word: str) -> bool:
    return word in IRREGULAR_PAST or (word.endswith("ed") and len(word) > 3 and word not in ("red", "speed", "need", "seed", "feed", "shed"))


def with_subject(line: str, who: str = "I") -> str:
    """Résumé lines drop their subject, and a reader needs to know who "Built a cache" is about."""
    first = re.match(r"[\w'-]+", line)
    word = first.group().lower().removeprefix("co-") if first else ""
    rest = line if re.match(r"\w*[A-Z]", line[1:]) or not line[:1].isupper() else line[:1].lower() + line[1:]
    if re.match(r"(?:I|My|We|Our)\b", line):
        return line if who == "I" else re.sub(r"^(?:I|We)\b", who, line)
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
    head = re.split(r"\b(?:with|at|for|of|in|on|from|since|who|to)\b|[,.;:]", line, maxsplit=1)[0].strip()
    if re.match(r"\d", line) or re.search(r"\b(?:experience|certificate|degree|knowledge|licen[cs]e|diploma|qualification|months|years|weeks)\b", line, re.I) and not A_ROLE.fullmatch(head):
        return f"{who} {'have' if who == 'I' else 'has'} {rest}"
    if head and A_ROLE.fullmatch(head):
        article = "" if re.match(r"(?:an?|the)\b", line, re.I) else "an " if rest[:1].lower() in "aeiou" else "a "
        return f"{who} was {article}{rest}"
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


CHECKS: dict[str, amounts.Check] = {
    **amounts.CHECKS, "metric": check_metric, "labels": check_labels, "better_source": check_better_source, "actor": check_actor, "class": check_class, "direction": check_direction,
    "ownership": check_ownership, "stage": check_stage, "target": check_target, "negation": check_negation, "superlatives": check_superlatives, "named_terms": check_named_terms,
    "setting": check_setting, "causation": check_causation,
}


def check(line: str, record: Record) -> list[Claim]:
    return amounts.run(CHECKS, line, record)
