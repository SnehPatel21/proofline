"""What a new wording added, and which source sentence each addition rests on. Runs in the browser too."""
from __future__ import annotations

import difflib
from dataclasses import dataclass

from . import quantity as qty
from .domains.resume import named_terms
from .evidence import read
from .model import Quote
from .text import STOP, concept, content, sentences, tokens


@dataclass
class Addition:
    """Words that were not in the original, and the source sentence behind them."""
    start: int
    end: int
    text: str
    quote: Quote | None


def additions(original: str, text: str, evidence: dict[str, str], citations: list[str]) -> list[Addition]:
    """Word-level additions. Each one points at the source sentence that shares the most words with it."""
    old, new = tokens(original), tokens(text)
    matcher = difflib.SequenceMatcher(a=[concept(t.text) for t in old], b=[concept(t.text) for t in new], autojunk=False)
    record, out = read(evidence, citations), []
    lines = [(s, a, b, body[a:b]) for s, body in record.trusted.items() for a, b in sentences(body)]
    for tag, _, _, j1, j2 in matcher.get_opcodes():
        if tag not in ("insert", "replace") or all(t.low in STOP for t in new[j1:j2]):
            continue
        start, end = new[j1].start, new[j2 - 1].end
        words, numbers = content(text[start:end]), {q.value for q in qty.extract(text[start:end])}
        best = max(lines, key=lambda row: len(content(row[3]) & words) + 2 * len({q.value for q in qty.extract(row[3])} & numbers), default=None)
        related = best and (content(best[3]) & words or {q.value for q in qty.extract(best[3])} & numbers)
        out.append(Addition(start, end, text[start:end], Quote.take(evidence, *best[:3]) if best and related else None))
    return out


def details(text: str) -> set[str]:
    """Things a reader can check: quantities and named tools. "One counter" says no more than "a counter"."""
    return {f"{q.value:g} {q.dimension} {q.noun}" for q in qty.extract(text) if q.value != 1 or q.dimension != "count"} | {t.lower() for t, _, _ in named_terms(text)}
