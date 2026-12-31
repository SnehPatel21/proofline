"""What each stage of a decision looked at, what it found and how long it took."""
from __future__ import annotations

import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .model import SUPPORTED, Claim, Quote

if TYPE_CHECKING:
    from .llm import Reply

PASSED, DOUBTED, REFUSED, SILENT = "passed", "doubted", "refused", "silent"      # silent: it had nothing to say, which is not an approval


@dataclass
class Step:
    stage: str
    outcome: str
    found: list[str]
    quotes: list[Quote] = field(default_factory=list)
    ms: float = 0.0         # code and models together. A replayed answer counts with the time it took when it was first asked
    full: int = 0           # questions the model answered with its reasons
    brief: int = 0          # questions it answered with a score alone


class Trace:
    """A step runs from the end of the one before it to the call of `close`."""

    def __init__(self, replies: list[Reply]) -> None:
        self.steps: list[Step] = []
        self._replies = replies         # the list the judge adds to
        self._start()

    def _start(self) -> None:
        self._at, self._seen = time.perf_counter(), len(self._replies)

    def close(self, stage: str, outcome: str, found: Iterable[str], quotes: Iterable[Quote] = ()) -> None:
        replies = self._replies[self._seen:]
        ms = (time.perf_counter() - self._at) * 1000 + sum(r.latency_ms for r in replies if r.replayed)
        self.steps.append(Step(stage, outcome, list(found), list(dict.fromkeys(quotes)), round(ms, 2), sum(not r.brief for r in replies), sum(r.brief for r in replies)))
        self._start()

    def checks(self, stage: str, found: list[Claim], notes: Iterable[str] = ()) -> None:
        """A step of typed checks. One finding with a fact behind it is enough to refuse."""
        against = [c for c in found if c.verdict != SUPPORTED]
        outcome = REFUSED if any(c.firm for c in against) else DOUBTED if against else PASSED if found else SILENT
        self.close(stage, outcome, [*(c.explanation for c in [*against, *(c for c in found if c.verdict == SUPPORTED)]), *notes], [q for c in found for q in c.quotes])
