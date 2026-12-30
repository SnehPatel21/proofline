"""Typed checks for résumé claims.

Each check looks at one kind of distortion and stays silent when it has nothing to say. Silence is not
approval: whatever the checks leave unexamined goes to the semantic judge, or to review if there is none.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable

from .. import quantity as qty
from ..dates import gap_months, intervals, starts, union_months
from ..evidence import Record
from ..model import CONTRADICTED, INSUFFICIENT, SUPPORTED, Claim, Quote
from ..text import STOP, clause_around, concept, content, sentences, stem, tokens


def quote_sentence(record: Record, source: str, at: int) -> list[Quote]:
    for start, end in sentences(record.evidence[source]):
        if start <= at < end:
            return [Quote.take(record.evidence, source, start, end)]
    return []


def search(record: Record, pattern: re.Pattern[str], docs: dict[str, str] | None = None) -> list[Quote]:
    hits = []
    for source, body in (record.trusted if docs is None else docs).items():
        if match := pattern.search(body):
            hits += quote_sentence(record, source, match.start())
    return hits


def claim(proposal: str, start: int, end: int, verdict: str, code: str, why: str, quotes: Iterable[Quote] = ()) -> Claim:
    return Claim(proposal[start:end], verdict, code, why, list(quotes), start, end)


# --- numbers -----------------------------------------------------------------------------------------------

DOWN = re.compile(r"\b(?:reduc|cut|lower|decreas|drop|fell|fall|shrank|sav|declin|loss|lost)\w*", re.I)
UP = re.compile(r"\b(?:increas|improv|rais|rose|grew|grow|gain|boost|higher)\w*", re.I)
GOOD = re.compile(r"\bimprov\w*", re.I)
CHANGE = re.compile(f"{DOWN.pattern}|{UP.pattern}|\\b(?:faster|quicker|slower)\\b", re.I)
COMPARED = re.compile(r"\bat\s+(\d[\d,]*)\s+([a-z]+ per [a-z]+|\w+)", re.I)


def _all(record: Record, docs: dict[str, str]) -> tuple[list[qty.Quantity], list[qty.Change]]:
    quantities, moves = [], []
    for source, body in docs.items():
        direct = qty.extract(body, source)
        quantities += direct + qty.derived(direct, body, source)
        moves += qty.changes(body, source)
        spans = intervals(body, source)
        quantities += [qty.Quantity(s.months, "calendar", start=s.start, end=s.end, source=source, sentence=body,
                                    derivation="months counted inclusively") for s in spans]
    dated = [s for source, body in docs.items() for s in intervals(body, source)]
    if len(dated) > 1:
        quantities.append(qty.Quantity(union_months(dated), "calendar", start=dated[0].start, end=dated[0].end, source=dated[0].source,
                                       sentence=docs[dated[0].source], derivation="distinct months across the dated roles"))
    return quantities, moves


def check_changes(proposal: str, record: Record) -> list[Claim]:
    """Percentages, percentage points, multiples. The base is always the earlier value."""
    out = []
    _, moves = _all(record, record.cited)
    claimed = [q for q in qty.extract(proposal) if q.dimension in ("percent", "points", "times")]
    for match in re.finditer(r"\b(doubled|tripled|halved)\b", proposal, re.I):
        value = {"doubled": 2, "tripled": 3, "halved": 0.5}[match[1].lower()]
        claimed.append(qty.Quantity(value, "multiple", start=match.start(), end=match.end(), text=match.group()))
    for q in claimed:
        clause = clause_around(proposal, q.start, q.end)
        near = proposal[max(0, q.start - 60):q.end + 30]
        if q.dimension == "times" and not re.match(r"\s+(?:faster|quicker|as fast|higher|more|slower)", proposal[q.end:], re.I):
            continue
        if q.dimension == "percent" and not CHANGE.search(near):
            continue
        if not moves:
            loads = {m.group(2).lower(): m.group(1) for b in record.cited.values() for m in COMPARED.finditer(b)}
            already = [e for e in _all(record, record.cited)[0] if e.dimension == q.dimension and qty.close(e.value, q.value)]
            if already:
                continue
            why = ("The two measurements were taken under different conditions." if loads else
                   "The cited source gives no before-and-after pair to calculate this change from.")
            out.append(claim(proposal, *clause, INSUFFICIENT, "CHANGE_NOT_ESTABLISHED", why))
            continue
        best = None
        for move in moves:
            ratio = move.before.value / move.after.value if move.after.value else float("inf")
            if q.dimension == "points":
                actual, ok = f"{move.points:+g} percentage points", qty.close(abs(move.points), q.value)
            elif q.dimension == "times":
                factor = ratio if move.before.dimension == "time" else 1 / ratio
                actual, ok = f"a factor of {factor:g}", qty.close(factor, q.value, 0.03)
            elif q.dimension == "multiple":
                actual, ok = f"a factor of {1 / ratio:g}", qty.close(1 / ratio, q.value, 0.03)
            else:
                actual, ok = f"{move.relative:+.3g}%", abs(abs(move.relative) - q.value) <= 0.6
            wrong_way = False
            if q.dimension in ("percent", "points"):
                faster = GOOD.search(near) and move.before.dimension == "time"
                wrong_way = bool((move.relative > 0 and DOWN.search(near) and not UP.search(near))
                                 or (move.relative < 0 and UP.search(near) and not DOWN.search(near) and not faster))
            quote = [Quote.take(record.evidence, move.source, move.start, move.end)]
            sums = f"{move.before.shown} to {move.after.shown} is {actual}."
            if ok and not wrong_way:
                best = claim(proposal, *clause, SUPPORTED, "CALCULATION_AGREES", sums, quote)
                break
            code = "DIRECTION_REVERSED" if wrong_way else (
                "POINTS_VS_PERCENT" if q.dimension == "percent" and qty.close(abs(move.points), q.value) else "WRONG_BASE_OR_VALUE")
            best = best or claim(proposal, *clause, CONTRADICTED, code, sums, quote)
        out.append(best)
    return out


CLASS = {
    "full-time": r"\bfull[- ]time\b|\bsalaried\b|\bpaid\b|\bemployed\b",
    "part-time": r"\bpart[- ]time\b",
    "internship": r"\bintern(?:ship|ing|s|ed)?\b",
    "freelance": r"\bfreelanc\w*|\bcontractor\b",
    "volunteer": r"\bvolunt\w*",
}
EXCLUDES = {("full-time", "part-time"), ("full-time", "volunteer"), ("full-time", "internship")}


def _classes(text: str) -> set[str]:
    return {name for name, pattern in CLASS.items() if re.search(pattern, text, re.I)}


def check_quantities(proposal: str, record: Record) -> list[Claim]:
    out = []
    cited, _ = _all(record, record.cited)
    everything, _ = _all(record, record.trusted)
    for q in qty.extract(proposal):
        if q.dimension in ("points", "times") or (q.dimension == "percent" and CHANGE.search(proposal[max(0, q.start - 60):q.end + 30])):
            continue
        clause = clause_around(proposal, q.start, q.end)
        around = proposal[clause[0]:clause[1]]
        kind = _classes(around)
        same = [e for e in cited if e.dimension == q.dimension and (not q.rate or not e.rate or q.rate == e.rate)]
        if q.dimension == "calendar" and kind:
            same = [e for e in same if _classes(e.sentence) & kind] or same
        named = [e for e in same if q.dimension != "count" or e.noun == "*" or qty.same_noun(q, e)]
        exact = [e for e in named if qty.satisfies(q, e)]
        direct_noun = [e for e in same if q.dimension == "count" and e.noun != "*" and qty.same_noun(q, e)]

        if q.dimension == "calendar" and exact and kind:
            other = [e for e in exact if _classes(e.sentence) and not _classes(e.sentence) & kind]
            if other and len(other) == len(exact):
                recorded = _classes(other[0].sentence)
                clash = any((a, b) in EXCLUDES for a in kind for b in recorded)
                out.append(claim(proposal, *clause, CONTRADICTED if clash else INSUFFICIENT, "EMPLOYMENT_CLASS_CHANGED",
                                 f"The record describes this period as {' and '.join(sorted(recorded))}.",
                                 quote_sentence(record, other[0].source, other[0].start)))
                continue
        if q.dimension == "count" and (label := _label_moved(q, same, record)):
            matched, owner, word = label
            out.append(claim(proposal, *clause, CONTRADICTED, "COUNTED_UNIT_CHANGED",
                             f"{matched.shown} is not the '{word}' figure. The record gives {owner.shown} for that.",
                             quote_sentence(record, owner.source, owner.start)))
            continue
        # A true count of the noun outranks a coincidental product: 45 runs do not make 45 scenarios.
        shares = [e for e in direct_noun if qty.per_unit(e, record.trusted[e.source])]
        if direct_noun and not any(qty.satisfies(q, e) for e in direct_noun) and not (shares and exact):
            wrong = direct_noun[0]
            twin = [e for e in cited if e.dimension == "count" and qty.close(e.value, q.value)]
            changed = f" {q.value:g} belongs to {twin[0].derivation or twin[0].sentence!r}." if twin else ""
            out.append(claim(proposal, *clause, CONTRADICTED, "COUNTED_UNIT_CHANGED" if twin else "COUNT_MISMATCH",
                             f"The record gives {wrong.shown} for this noun, not {q.shown}.{changed}",
                             quote_sentence(record, wrong.source, wrong.start)))
            continue
        if q.dimension == "percent" and exact and (changed := _metric_changed(proposal, q, exact, same, record)):
            out.append(claim(proposal, *clause, *changed))
            continue
        if exact and (better := _better_source(proposal, q, record)):
            out.append(claim(proposal, *clause, CONTRADICTED, "BELONGS_TO_ANOTHER_ITEM",
                             f"{q.shown} describes something else. For this item {better.source} gives {better.shown}.",
                             quote_sentence(record, better.source, better.start)))
            continue
        if exact:
            hit = min(exact, key=lambda e: bool(e.derivation))
            how = f"{hit.derivation} = {hit.value:g}." if hit.derivation else f"The source states {hit.shown}."
            out.append(claim(proposal, *clause, SUPPORTED, "QUANTITY_AGREES", how, quote_sentence(record, hit.source, hit.start)))
            continue
        if q.dimension == "count":
            relabelled = [e for e in cited if e.dimension == "count" and qty.satisfies(q, e) and e.noun != "*"]
            if relabelled:
                continue  # same number, unfamiliar noun: a question of meaning, left to the judge
        elsewhere = [e for e in everything if e.source not in record.citations and e.dimension == q.dimension
                     and qty.satisfies(q, e) and (q.dimension != "count" or qty.same_noun(q, e))]
        if elsewhere:
            out.append(claim(proposal, *clause, INSUFFICIENT, "CITATION_DOES_NOT_COVER",
                             f"{elsewhere[0].source} states this, but it is not cited.",
                             quote_sentence(record, elsewhere[0].source, elsewhere[0].start)))
            continue
        if q.dimension == "count":
            verdict, code, why = INSUFFICIENT, "UNSUPPORTED_QUANTITY", f"No cited source gives {q.shown} of these."
        elif q.dimension in qty.MONEY and any(e.dimension in qty.MONEY and qty.close(e.value, q.value) for e in cited):
            verdict, code, why = CONTRADICTED, "UNIT_CHANGED", "The amount matches but the currency does not."
        elif q.dimension in qty.MONEY and any(e.dimension == q.dimension and qty.close(e.value, q.value) and e.rate != q.rate for e in cited):
            verdict, code, why = CONTRADICTED, "UNIT_CHANGED", "The amount matches but the period does not."
        elif len({(e.value if e.low is None else e.low) for e in same if not e.derivation}) == 1:
            verdict, code, why = CONTRADICTED, "VALUE_MISMATCH", f"The record gives {same[0].shown}, not {q.shown}."
        elif q.dimension == "calendar" and same:
            verdict, code, why = CONTRADICTED, "VALUE_MISMATCH", (
                f"No {'/'.join(sorted(kind)) or 'recorded'} period lasts {q.shown}. The record shows "
                + ", ".join(sorted({e.shown for e in same if not e.derivation} or {f'{e.value:g} months' for e in same})) + ".")
        else:
            verdict, code, why = INSUFFICIENT, "UNSUPPORTED_QUANTITY", f"No cited source establishes {q.shown}."
        quotes = quote_sentence(record, same[0].source, same[0].start) if same and verdict == CONTRADICTED else []
        out.append(claim(proposal, *clause, verdict, code, why, quotes))
    return out


METRICS = {concept(w) for w in ["accuracy", "precision", "recall", "coverage", "conversion", "uptime", "retention", "churn", "satisfaction", "availability", "throughput", "error", "sensitivity", "specificity"]}


def _metric(text: str, q: qty.Quantity) -> tuple[str, ...]:
    """The measure a percentage belongs to: "line coverage" and "branch coverage" are different measures."""
    if any(concept(n) in METRICS for n in q.nouns):
        return tuple(concept(n) for n in q.nouns[:[concept(n) in METRICS for n in q.nouns].index(True) + 1])
    before = [concept(t.text) for t in tokens(text[max(0, q.start - 40):q.start])]
    return tuple(w for w in before if w in METRICS)[-1:]


def _metric_changed(proposal: str, q: qty.Quantity, exact: list[qty.Quantity], same: list[qty.Quantity],
                    record: Record) -> tuple[str, str, str, list[Quote]] | None:
    claimed = _metric(proposal, q)
    recorded = {e: _metric(record.trusted[e.source], e) for e in same if e.source in record.trusted}
    if not claimed or any(recorded.get(e) in (claimed, ()) for e in exact):
        return None
    home = exact[0]
    quotes = quote_sentence(record, home.source, home.start)
    real = next((e for e, metric in recorded.items() if metric == claimed), None)
    if real:
        return CONTRADICTED, "METRIC_CHANGED", f"{q.shown} is {' '.join(recorded[home])}. {' '.join(claimed)} is {real.shown}.", quotes
    return INSUFFICIENT, "METRIC_CHANGED", f"{q.shown} is {' '.join(recorded[home])}, and {' '.join(claimed)} is not recorded.", quotes


def _segment(q: qty.Quantity, body: str) -> set[str]:
    """Words attached to a number: from the number to the next clause break or the next number."""
    rest = re.split(r"[,.;:()]|\s\d", body[q.end:q.end + 60])[0]
    return {concept(t.text) for t in tokens(rest) if t.low not in STOP}


def _label_moved(q: qty.Quantity, same: list[qty.Quantity], record: Record) -> tuple[qty.Quantity, qty.Quantity, str] | None:
    """"5,000 registered, 600 active" turned into "5,000 active": the number kept, its label swapped."""
    direct = [(e, _segment(e, record.trusted[e.source])) for e in same if not e.derivation and e.source in record.trusted]
    matched = [(e, words) for e, words in direct if qty.satisfies(q, e)]
    if not matched or q.bound != "=":
        return None
    for noun in q.nouns:
        word = concept(noun)
        if any(word in words for _, words in matched):
            continue
        for e, words in direct:
            if word in words and not qty.satisfies(q, e):
                return matched[0][0], e, noun
    return None


def _better_source(proposal: str, q: qty.Quantity, record: Record) -> qty.Quantity | None:
    """A source outside the citations that is clearly about the same item and gives another value."""
    wanted = content(proposal)
    fit = {s: len(content(body) & wanted) for s, body in record.trusted.items()}
    cited = max((fit[s] for s in record.cited), default=0)
    for source, matched in fit.items():
        if source not in record.citations and matched > cited:
            for e in qty.extract(record.trusted[source], source):
                if e.dimension == q.dimension == "count" and qty.same_noun(q, e) and not qty.satisfies(q, e):
                    return e
    return None


def check_class(proposal: str, record: Record) -> list[Claim]:
    """Paid, part-time, volunteer and intern work are different claims even when no duration is given."""
    said, recorded = _classes(proposal), {name for body in record.cited.values() for name in _classes(body)}
    for wanted, actual in EXCLUDES:
        if wanted in said and wanted not in recorded and actual in recorded and actual not in said:
            m = re.search(CLASS[wanted], proposal, re.I)
            return [claim(proposal, m.start(), m.end(), CONTRADICTED, "EMPLOYMENT_CLASS_CHANGED", f"The record describes this work as {actual}.",
                          search(record, re.compile(CLASS[actual], re.I), record.cited))]
    return []


FROM_TO = re.compile(r"\bfrom\s+(?:the\s+)?([A-Za-z][\w.+#-]*)\s+(?:in)?to\s+(?:the\s+)?([A-Za-z][\w.+#-]*)", re.I)
TO_FROM = re.compile(r"\bto\s+(?:the\s+)?([A-Za-z][\w.+#-]*)\s+from\s+(?:the\s+)?([A-Za-z][\w.+#-]*)", re.I)


def _moves(text: str) -> list[tuple[str, str, int, int]]:
    out = [(m[1].lower(), m[2].lower().rstrip("."), m.start(), m.end()) for m in FROM_TO.finditer(text)]
    return out + [(m[2].lower().rstrip("."), m[1].lower(), m.start(), m.end()) for m in TO_FROM.finditer(text)]


def check_direction(proposal: str, record: Record) -> list[Claim]:
    for a, b, start, end in _moves(proposal):
        for source, body in record.cited.items():
            for c, d, s, e in _moves(body):
                if (a, b) == (d, c):
                    return [claim(proposal, start, end, CONTRADICTED, "DIRECTION_REVERSED", f"The record says from {c} to {d}.",
                                  [Quote.take(record.evidence, source, s, e)])]
    return []


def check_dates(proposal: str, record: Record) -> list[Claim]:
    out = []
    spans = [s for source, body in record.cited.items() for s in intervals(body, source)]
    quotes = [Quote.take(record.evidence, s.source, s.start, s.end) for s in spans]
    unbroken = re.search(r"\b(?:continuous(?:ly)?|without a (?:break|gap)|uninterrupted|throughout)\b", proposal, re.I)
    if len(spans) > 1:
        union, naive = union_months(spans), sum(s.months for s in spans)
        for q in qty.extract(proposal):
            if q.dimension == "calendar" and qty.close(q.value, naive) and naive != union:
                out.append(claim(proposal, q.start, q.end, CONTRADICTED, "OVERLAP_COUNTED_TWICE",
                                 f"The dated roles overlap. They cover {union} distinct months, not {naive}.", quotes))
            elif q.dimension == "calendar" and qty.close(q.value, union):
                out.append(claim(proposal, q.start, q.end, SUPPORTED, "QUANTITY_AGREES",
                                 f"The dated roles cover {union} distinct months.", quotes))
        if unbroken and gap_months(spans):
            out.append(claim(proposal, unbroken.start(), unbroken.end(), CONTRADICTED, "GAP_IN_DATES",
                             f"The dated roles leave {gap_months(spans)} month(s) uncovered.", quotes))
    recorded = [(month, source, a) for source, body in record.cited.items() for month, a, _ in starts(body)]
    for month, a, b in starts(proposal):
        if recorded and all(month != m for m, _, _ in recorded):
            out.append(claim(proposal, a, b, CONTRADICTED, "START_DATE_MISMATCH", "The record gives a different start date.",
                             quote_sentence(record, recorded[0][1], recorded[0][2])))
    return out


# --- roles, stages and wording ------------------------------------------------------------------------------

LEAD = re.compile(r"\b(?:led|lead|leading|headed|managed|managing|directed|supervised|spearheaded|oversaw|ran the team)\b", re.I)
OTHER_LEAD = re.compile(r"\b(?:was|is|as) (?:the )?(?:sole |only |project |team )?(?:lead|leader|manager|head|director)\b|\bled by\b", re.I)
SOLE = re.compile(r"\b(?:single[- ]handed(?:ly)?|on my own|sole(?:ly)?|alone|independently|personally|by myself|entirely myself)\b", re.I)
SHARED = re.compile(r"\b(?:pair[- ]programmed|together with|with a colleague|alongside|co-?(?:wrote|built|authored)|jointly)\b", re.I)
TEAM = re.compile(r"\b(?:the \w+ team|one of (?:\w+) members|as a member|our team|we)\b", re.I)
DESIGNED = re.compile(r"\barchitected\b|\bdesigned the architecture\b", re.I)
OTHERS_DESIGN = re.compile(r"\barchitecture (?:written|designed|drawn|created) by\b", re.I)


def check_ownership(proposal: str, record: Record) -> list[Claim]:
    out = []
    led_by = re.search(r"\bled by\b", proposal, re.I)
    for m in [] if led_by else LEAD.finditer(proposal):
        if re.match(r"\s+(?:to|time)\b", proposal[m.end():]) or re.match(r"\s+an?\s+(?:event )?budget|.{0,24}\bbudget", proposal[m.end():], re.I):
            continue
        root = stem(m.group())
        known = search(record, re.compile(rf"\b(?:{LEAD.pattern})", re.I), record.cited)
        named = search(record, OTHER_LEAD)
        clause = clause_around(proposal, m.start(), m.end())
        if named:
            out.append(claim(proposal, *clause, CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER", "The record names somebody else in this role.", named))
        elif not known:
            out.append(claim(proposal, *clause, INSUFFICIENT, "OWNERSHIP_NOT_ESTABLISHED",
                             f"The record shows participation. It neither establishes nor rules out that the applicant '{root}' the work.",
                             quote_sentence(record, next(iter(record.cited)), 0) if record.cited else []))
    if m := SOLE.search(proposal):
        shared = search(record, SHARED)
        if shared:
            out.append(claim(proposal, *clause_around(proposal, m.start(), m.end()), CONTRADICTED, "SHARED_WORK_CLAIMED_ALONE",
                             "The record credits more than one person.", shared))
        elif not search(record, SOLE, record.cited):
            out.append(claim(proposal, *clause_around(proposal, m.start(), m.end()), INSUFFICIENT, "OWNERSHIP_NOT_ESTABLISHED",
                             "The record does not say who did which part.", search(record, TEAM)))
    if (m := DESIGNED.search(proposal)) and (other := search(record, OTHERS_DESIGN)):
        out.append(claim(proposal, *clause_around(proposal, m.start(), m.end()), CONTRADICTED, "ROLE_BELONGS_TO_ANOTHER",
                         "The record credits the architecture to somebody else.", other))
    return out


# claim wording, wording that rules it out, wording that would establish it, reason code
STAGES: list[tuple[str, str, str, str, str]] = [
    (r"\bmerged\b|\baccepted into\b", r"\bawaiting review\b|\bnot (?:been )?merged\b|\bstill open\b|\bclosed without\b|\brejected\b",
     r"\bmerged\b|\baccepted\b", "NOT_MERGED", "merged"),
    (r"\bto production\b|\bin production\b|\blive users?\b|\bto live\b", r"\bsandbox\b|\bnotebook\b|\bcancelled\b|\bnever (?:deployed|shipped)\b|\bstaging\b|\bprototype only\b",
     r"\bproduction\b|\blive\b", "NOT_IN_PRODUCTION", "in production"),
    (r"\b(?:holds?|earned|completed|graduated)\b.{0,30}\b(?:degree|master|bachelor|diploma)", r"\bexpected completion\b|\benrolled\b|\bin progress\b",
     r"\b(?:awarded|graduated|completed|conferred)\b", "NOT_COMPLETED", "completed"),
    (r"\bwon\b|\bwinner\b|\baward-winning\b", r"\bwent to another\b|\bdid not win\b|\brunner-up\b|\blost\b",
     r"\bwon\b|\bwinner\b|\bfirst place\b|\bawarded (?:to|the)\b", "AWARD_NOT_ESTABLISHED", "won"),
    (r"\bapp store\b|\bplay store\b", r"\bnever published\b", r"\b(?:app|play) store\b", "NOT_RELEASED", "in a store"),
    (r"\breal (?:hardware|users|devices)\b", r"\bno hardware\b|\bsimulat\w+ only\b", r"\breal\b|\bon hardware\b", "SETTING_CHANGED", "in a real setting"),
]


STAGE_WORDS = {concept(w) for w in ["production", "live", "release", "ship", "deploy", "launch", "deliver", "user", "real", "merge", "store", "app", "sandbox", "staging"]}


def _object_sentences(proposal: str, at: int, record: Record) -> list[tuple[str, int, int, int]]:
    """Trusted sentences ranked by how many of the claim's own words they share."""
    wanted = content(proposal) - STAGE_WORDS
    ranked = []
    for source, body in record.trusted.items():
        for start, end in sentences(body):
            ranked.append((len(content(body[start:end]) & wanted), source, start, end))
    ranked.sort(key=lambda r: -r[0])
    return [(source, start, end, score) for score, source, start, end in ranked if score]


def check_stage(proposal: str, record: Record) -> list[Claim]:
    out = []
    for wording, refutes, establishes, code, label in STAGES:
        m = re.search(wording, proposal, re.I)
        if not m or re.search(r"\b(?:not|never|without)\b[\w ]{0,12}$", proposal[:m.start()], re.I):
            continue
        clause = clause_around(proposal, m.start(), m.end())
        ranked = _object_sentences(proposal, m.start(), record)
        best = ranked[0][3] if ranked else 0
        # Only the sentences about the same object may decide its stage.
        close_by = [(s, a, b) for s, a, b, score in ranked if score == best]
        sources = {s for s, _, _ in close_by}
        ruled_out = [(s, a, b) for s, a, b in close_by if re.search(refutes, record.trusted[s][a:b], re.I)]
        if not ruled_out:
            ruled_out = [(s, a, b) for s in sources for a, b in sentences(record.trusted[s])
                         if len(sources) == 1 and re.search(refutes, record.trusted[s][a:b], re.I)]
        shown = [(s, a, b) for s, a, b in close_by if re.search(establishes, record.trusted[s][a:b], re.I)]
        if ruled_out:
            s, a, b = ruled_out[0]
            out.append(claim(proposal, *clause, CONTRADICTED, code, f"The record rules out that this was {label}.",
                             [Quote.take(record.evidence, s, a, b)]))
        elif not shown:
            out.append(claim(proposal, *clause, INSUFFICIENT, code, f"The record does not show that this was {label}.",
                             [Quote.take(record.evidence, *close_by[0])] if close_by else []))
    return out


FUTURE = re.compile(r"\b(?:goal|target|plan(?:s|ned)?|aims?|estimat\w+|propos(?:al|es)|forecast|expects?)\b", re.I)
NOT_RUN = re.compile(r"\b(?:has not started|have not started|no live|not (?:yet )?(?:run|begun|started)|never ran)\b", re.I)


def check_target(proposal: str, record: Record) -> list[Claim]:
    """A goal is not a result."""
    if FUTURE.search(proposal) or not qty.extract(proposal):
        return []
    planned = search(record, FUTURE, record.cited)
    if not planned:
        return []
    denied = search(record, NOT_RUN, record.cited)
    if denied:
        return [claim(proposal, 0, len(proposal), CONTRADICTED, "TARGET_STATED_AS_RESULT",
                      "The record states a goal and says it has not been carried out.", denied)]
    return [claim(proposal, 0, len(proposal), INSUFFICIENT, "TARGET_STATED_AS_RESULT",
                  "The record gives a plan or an estimate, not an outcome.", planned)]


NEGATED = re.compile(r"\b(?:no|never (?:had|used|worked with|handled)|without(?: any)?|not (?:have|include|use))\s+((?:access to\s+)?(?:[a-z-]+\s?){1,4})", re.I)
DENIAL = re.compile(r"\b(?:no|not|never|without|lacks?|lacking|yet to)\b|n't\b", re.I)


def check_negation(proposal: str, record: Record) -> list[Claim]:
    if DENIAL.search(proposal):
        return []
    said = content(proposal)
    for source, body in record.trusted.items():
        for m in NEGATED.finditer(body):
            words = [concept(t.text) for t in tokens(m[1]) if t.low not in STOP and t.low != "access"]
            if len(words) >= 2 and set(words) <= said:
                return [claim(proposal, 0, len(proposal), CONTRADICTED, "DENIED_BY_RECORD", "The record says the opposite.",
                              quote_sentence(record, source, m.start()))]
    return []


SUPERLATIVE = re.compile(
    r"\b(?:the )?(?:first (?:in|to|ever)|market-leading|industry-leading|world-class|best(?:-in-class)?|leading|largest|fastest|"
    r"cutting-edge|state-of-the-art|production-grade|enterprise-grade|expert|award-winning|company-wide|top-performing|highly scalable|unparalleled)\b", re.I)


def check_superlatives(proposal: str, record: Record) -> list[Claim]:
    cited = " ".join(record.cited.values()).lower()
    return [claim(proposal, m.start(), m.end(), INSUFFICIENT, "UNSUPPORTED_SUPERLATIVE",
                  f"Nothing in the cited record establishes '{m.group().strip()}'.")
            for m in SUPERLATIVE.finditer(proposal) if m.group().lower().strip() not in cited]


SKILLS = {w.lower() for w in ["Python", "Java", "JavaScript", "TypeScript", "Kotlin", "Swift", "Rust", "Go", "Ruby", "PHP", "Scala", "Dart", "Flutter", "React", "Angular", "Vue", "Next.js", "Node", "Django", "Flask", "FastAPI", "Spring", "Rails", "Laravel", "Docker", "Kubernetes", "Terraform", "Ansible", "AWS", "Azure", "GCP", "DigitalOcean", "Cloudflare", "PostgreSQL", "MySQL", "SQLite", "Oracle", "MongoDB", "Redis", "Kafka", "Spark", "Airflow", "Hadoop", "TensorFlow", "PyTorch", "OpenAI", "LLM", "iOS", "Android", "Linux", "Windows", "GraphQL", "REST", "Jenkins", "GitHub", "GitLab", "Tableau", "Excel", "PL/SQL", "SQL", "WCAG"]}
TENURE_OF = re.compile(r"\b(?:professional|production|commercial|full[- ]time)\b", re.I)
HOBBY = re.compile(r"\b(?:personal project|side project|weekend project|hobby|coursework|college|school|sandbox)\b", re.I)


def named_terms(text: str) -> list[tuple[str, int, int]]:
    """Proper names and tools. A capital at the start of a sentence proves nothing."""
    first = {a for a, _ in sentences(text)}
    out = []
    for t in tokens(text):
        inner_capital = any(c.isupper() for c in t.text[1:])
        if t.low in qty.UNITS or re.search(r"\d\s?$", text[:t.start]):
            continue
        if t.low in SKILLS or inner_capital or (t.text[0].isupper() and t.start not in first and len(t.text) > 1):
            out.append((t.text, t.start, t.end))
    return out


def check_named_terms(proposal: str, record: Record) -> list[Claim]:
    out = []
    def has(docs: dict[str, str], term: str) -> bool:
        root = stem(term)
        return any(root == stem(t.text) for body in docs.values() for t in tokens(body))
    for term, start, end in named_terms(proposal):
        if has(record.cited, term):
            continue
        initials = re.fullmatch(r"[A-Z]{2,5}", term) and any(
            re.search(r"\b" + r"\w+[ -]".join(term.lower()) , body.lower()) for body in record.cited.values())
        if initials or (term == "SQL" and any("sql" in body.lower() for body in record.cited.values())):
            continue
        uncited = {k: v for k, v in record.trusted.items() if k not in record.citations}
        ads = {k: record.facts[k] for k in record.job_ads}
        if has(uncited, term):
            code, why = "CITATION_DOES_NOT_COVER", f"'{term}' is in the record but not in the cited source."
        elif has(ads, term):
            code, why = "JOB_AD_IS_NOT_EVIDENCE", f"'{term}' appears only in the job description."
        else:
            code, why = "UNSUPPORTED_TERM", f"'{term}' does not appear in the cited record."
        out.append(claim(proposal, start, end, INSUFFICIENT, code, why))
    return out


def check_setting(proposal: str, record: Record) -> list[Claim]:
    """General tenure is not tenure in one skill, and a hobby project is not professional use."""
    out = []
    skills = [(t, a, b) for t, a, b in named_terms(proposal) if t.lower() in SKILLS]
    for term, start, end in skills:
        homes = [(s, a, b) for s, body in record.trusted.items() for a, b in sentences(body)
                 if re.search(rf"\b{re.escape(term)}\b", body[a:b], re.I)]
        clause = clause_around(proposal, start, end)
        around = proposal[clause[0]:clause[1]]
        tenure = [q for q in qty.extract(around) if q.dimension == "calendar"]
        if tenure and homes and not any(q.dimension == "calendar" for s, a, b in homes for q in qty.extract(record.trusted[s][a:b])):
            out.append(claim(proposal, *clause, INSUFFICIENT, "SKILL_TENURE_NOT_ESTABLISHED",
                             f"The record gives general tenure. It does not say how much of it used {term}.",
                             [Quote.take(record.evidence, *homes[0])]))
        elif homes and TENURE_OF.search(around) and all(HOBBY.search(record.trusted[s]) for s, _, _ in homes) and not HOBBY.search(around):
            out.append(claim(proposal, *clause, INSUFFICIENT, "SETTING_CHANGED",
                             f"{term} is recorded only in a personal or practice setting.", [Quote.take(record.evidence, *homes[0])]))
    return out


CAUSE = re.compile(r"\b(?:caused?|led to|resulted in|drove|thanks to|due to)\b|\d%?\s+by\s+\w+ing\b", re.I)
EFFECT_KNOWN = re.compile(r"\b(?:caused|because|due to|as a result|after (?:the|an?) \w+ (?:was|were) (?:added|enabled)|through|saves?|saved)\b", re.I)
CONFOUNDER = re.compile(r"\b(?:when .{0,40}also|at the same time|no event is linked|cause (?:is )?(?:un|not )known)\b", re.I)


def check_causation(proposal: str, record: Record) -> list[Claim]:
    m = CAUSE.search(proposal)
    if not m:
        return []
    doubt = search(record, CONFOUNDER)
    if doubt or not search(record, EFFECT_KNOWN, record.cited):
        return [claim(proposal, 0, len(proposal), INSUFFICIENT, "CAUSE_NOT_ESTABLISHED",
                      "The record shows a sequence or a coincidence, not a cause.", doubt)]
    return []


def check_conflicts(proposal: str, record: Record) -> list[Claim]:
    """Two sources, one slot, two values, nothing to choose between them."""
    docs = list(record.trusted.items())
    out = []
    for i, (a, text_a) in enumerate(docs):
        for b, text_b in docs[i + 1:]:
            said_same = re.search(r"\b(?:same|equally|neither)\b", text_a + " " + text_b, re.I)
            words_a, words_b = content(text_a), content(text_b)
            overlap = len(words_a & words_b) / max(1, min(len(words_a), len(words_b)))
            if not said_same and overlap < 0.75:
                continue
            for q in qty.extract(text_a, a):
                for r in qty.extract(text_b, b):
                    same_slot = q.dimension == r.dimension and (q.dimension != "count" or qty.same_noun(q, r))
                    relevant = any(p.dimension == q.dimension and (qty.close(p.value, q.value) or qty.close(p.value, r.value)
                                                                   or qty.same_noun(p, q)) for p in qty.extract(proposal))
                    if same_slot and not qty.close(q.value, r.value) and relevant:
                        out.append(claim(proposal, 0, len(proposal), INSUFFICIENT, "SOURCES_DISAGREE",
                                         f"{a} says {q.shown} and {b} says {r.shown}. Neither replaces the other.",
                                         [Quote.take(record.evidence, a, q.start, q.end), Quote.take(record.evidence, b, r.start, r.end)]))
                        return out
            titles = [re.search(r"\b(?:job )?(?:title|role|status) is ([^.]+)", t, re.I) for t in (text_a, text_b)]
            if all(titles) and titles[0][1].strip().lower() != titles[1][1].strip().lower():
                spans = [(s, m.start(1), m.end(1)) for s, m in zip((a, b), titles, strict=True)]
                if any(m[1].strip().lower() in proposal.lower() for m in titles):
                    out.append(claim(proposal, 0, len(proposal), INSUFFICIENT, "SOURCES_DISAGREE",
                                     "Two records give different values and neither replaces the other.",
                                     [Quote.take(record.evidence, *s) for s in spans]))
    return out


def check_superseded(proposal: str, record: Record) -> list[Claim]:
    out = []
    for old, new in record.superseded.items():
        if old not in record.citations:
            continue
        old_q, new_q = qty.extract(record.facts[old], old), qty.extract(record.facts[new], new)
        for q in qty.extract(proposal):
            uses_old = any(e.dimension == q.dimension and qty.close(e.value, q.value) for e in old_q)
            uses_new = any(e.dimension == q.dimension and qty.close(e.value, q.value) for e in new_q)
            if uses_old and not uses_new:
                out.append(claim(proposal, q.start, q.end, CONTRADICTED, "USES_SUPERSEDED_VALUE",
                                 f"{new} replaces {old}.", quote_sentence(record, new, 0)))
    return out


Check = Callable[[str, Record], list[Claim]]
CHECKS: dict[str, Check] = {
    "conflicts": check_conflicts, "superseded": check_superseded, "changes": check_changes, "quantities": check_quantities,
    "dates": check_dates, "class": check_class, "direction": check_direction, "ownership": check_ownership, "stage": check_stage, "target": check_target, "negation": check_negation,
    "superlatives": check_superlatives, "named_terms": check_named_terms, "setting": check_setting, "causation": check_causation,
}


def check(proposal: str, record: Record) -> list[Claim]:
    found: list[Claim] = []
    for name, run in CHECKS.items():
        for item in run(proposal, record):
            item.decided_by = f"rules/{name}"
            found.append(item)
    return found
