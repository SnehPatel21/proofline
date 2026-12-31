"""Every way of telling a limit against every other, on both sides of the point where the answer changes.

    proofline boundaries --out runs/boundaries.json

A pair is two sentences about one thing: what the source says and what the line says. Its expected answer comes from
counting and never from the code under test. Each wording is written down as a plain question about one number ("is it 40
or more?"), the question is asked about every number near the two limits, and then three rules give the answer:

    the line holds for every number the source allows      supported
    it holds for none of them                              contradicted
    it holds for some                                      insufficient
"""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from .domains import resume
from .evidence import read
from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED
from .runner import provenance

Question = Callable[[float], bool]


@dataclass(frozen=True)
class Statement:
    """A wording, the numbers in it, and the question it answers with yes."""
    kind: str
    text: str
    ends: tuple[int, ...]
    holds: Question


# kind -> the question, and the wordings. {0} is the bare number and {1} the number with its unit.
LIMITS: dict[str, tuple[Callable[[int], Question], list[str]]] = {
    "exactly": (lambda n: lambda x: x == n, ["{1}", "exactly {1}"]),
    "at least": (lambda n: lambda x: x >= n, ["at least {1}", "no less than {1}", "a minimum of {1}", "{1} or more"]),
    "more than": (lambda n: lambda x: x > n, ["more than {1}", "above {1}", "upwards of {1}"]),
    "at most": (lambda n: lambda x: x <= n, ["at most {1}", "no more than {1}", "up to {1}", "{1} or less"]),
    "less than": (lambda n: lambda x: x < n, ["less than {1}", "under {1}", "below {1}"]),
}
RANGES = ["{0} to {2}", "between {0} and {2}"]
# What is measured, whether it only comes in whole numbers, and how a number is written with it.
THINGS = [
    ("Trained {} at the centre.", True, "{} volunteers"),
    ("Handled {} per week at the help desk.", False, "{} support tickets"),
    ("The nightly backup takes {}.", False, "{} minutes"),
    ("The cache answers {} of requests.", False, "{}%"),
    ("The raffle raised {} for the school.", False, "£{}"),
    ("The parcels weigh {} on the scale.", False, "{} kg"),
]


def statements(unit: str, value: int, wide: tuple[int, int] | None = None) -> Iterator[Statement]:
    if wide:
        low, high = wide
        for wording in RANGES:
            text = wording.format(unit.format(low) if unit.startswith("£") or unit.endswith("%") else low, "", unit.format(high))
            yield Statement("range", text, wide, lambda x, low=low, high=high: low <= x <= high)
        return
    for kind, (question, wordings) in LIMITS.items():
        for wording in wordings:
            yield Statement(kind, wording.format(value, unit.format(value)), (value,), question(value))


def expected(source: Statement, claim: Statement, whole: bool) -> str:
    """Asked of every number near the ends, in quarters unless the thing only comes whole. No answer changes between two neighbours."""
    ends = [*source.ends, *claim.ends]
    step = 1.0 if whole else 0.25
    near = [min(ends) - 2 + i * step for i in range(int((max(ends) - min(ends) + 4) / step) + 1)]
    held = [claim.holds(x) for x in near if source.holds(x)]
    return SUPPORTED if all(held) else INSUFFICIENT if any(held) else CONTRADICTED


def pairs() -> Iterator[tuple[str, str, str, str, str]]:
    """(kinds, source sentence, line, expected answer, thing)"""
    for sentence, whole, unit in THINGS:
        firsts = [*statements(unit, 40), *statements(unit, 0, (40, 60))]
        for source in firsts:
            others = (20, 39, 40, 41, 80) if source.kind != "range" else (20, 39, 40, 41, 50, 59, 60, 61, 80)
            claims = [c for n in others for c in statements(unit, n)] + [c for wide in ((20, 39), (20, 40), (39, 61), (40, 41), (40, 60), (60, 80), (61, 80)) for c in statements(unit, 0, wide)]
            for claim in claims:
                yield f"{source.kind} / {claim.kind}", sentence.format(source.text), sentence.format(claim.text), expected(source, claim, whole), unit


def answer(source: str, line: str) -> str:
    """What the typed checks say about the number in the line. Two ends of a range have to agree, and silence is an answer too."""
    found = {c.verdict for c in resume.check(line, read({"e1": source}, ["e1"])) if c.start >= 0 and any(ch.isdigit() for ch in c.text)}
    return next(iter(found)) if len(found) == 1 else "silent" if not found else "divided"


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published. Every pair has an answer that follows from counting, so nothing less than all of them will do."""
    wanted = sum(1 for _ in pairs())
    return ([f"covers {result['pairs']:,} of {wanted:,} pairs"] if result["pairs"] != wanted else []) + ([f"has {result['pairs'] - result['right']} pairs wrong"] if result["right"] != result["pairs"] else [])


def evaluate() -> dict[str, Any]:
    total, right, confusion, wrong, made_by = Counter(), Counter(), Counter(), [], provenance("boundaries")
    for kinds, source, line, answer_expected, _ in pairs():
        given = answer(source, line)
        total[kinds] += 1
        right[kinds] += given == answer_expected
        confusion[answer_expected, given] += 1
        if given != answer_expected:
            wrong.append({"source": source, "line": line, "expected": answer_expected, "given": given})
    return {
        **made_by,
        "pairs": sum(total.values()), "right": sum(right.values()),
        "by_kind": {kinds: {"right": right[kinds], "of": total[kinds]} for kinds in total},
        "confusion": {e: {g: confusion[e, g] for g in (SUPPORTED, CONTRADICTED, INSUFFICIENT, "silent", "divided") if confusion[e, g]} for e in (SUPPORTED, CONTRADICTED, INSUFFICIENT)},
        "called_supported_wrongly": sum(n for (e, g), n in confusion.items() if g == SUPPORTED and e != SUPPORTED),
        "wrong": wrong[:40],
    }
