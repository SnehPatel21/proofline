"""A number in a sentence is a set of values.

"At least 40" does not say 40. It says: some value, and 40 is the smallest it can be. So what a source states and what a
claim states are compared as sets, and there are only three ways in which one set can lie to another:

    the source's set lies inside the claim's   whatever the true value is, the claim holds        supported
    the two sets have no value in common       whatever the true value is, the claim is false     contradicted
    anything else                              some possible values fit the claim, others do not  insufficient

The ends decide the hard cases. [40, inf) holds 40 and (40, inf) does not, and that is the whole difference between
"at least 40" and "more than 40".
"""
from __future__ import annotations

from dataclasses import dataclass
from math import ceil, floor, inf, isinf

from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED


@dataclass(frozen=True)
class Values:
    """Every value between two ends. Each end may belong to the set or not."""
    low: float = -inf
    high: float = inf
    low_in: bool = True
    high_in: bool = True

    def __post_init__(self) -> None:
        if self.low > self.high or self.low == self.high and not (self.low_in and self.high_in):
            raise ValueError(f"Nothing lies between {self.low} and {self.high} here.")

    def __contains__(self, value: float) -> bool:
        above = value > self.low or value == self.low and self.low_in
        below = value < self.high or value == self.high and self.high_in
        return above and below

    def inside(self, other: Values) -> bool:
        """Is every value of this set also in the other?"""
        starts = self.low > other.low or self.low == other.low and (other.low_in or not self.low_in)
        stops = self.high < other.high or self.high == other.high and (other.high_in or not self.high_in)
        return starts and stops

    def apart(self, other: Values) -> bool:
        """Do the two have no value in common?"""
        return self._before(other) or other._before(self)

    def _before(self, other: Values) -> bool:
        return self.high < other.low or self.high == other.low and not (self.high_in and other.low_in)

    def whole(self) -> Values:
        """The same statement about things that come whole: "more than 40 people" is 41 people or more."""
        low = self.low if isinf(self.low) else ceil(self.low) if self.low_in else floor(self.low) + 1
        high = self.high if isinf(self.high) else floor(self.high) if self.high_in else ceil(self.high) - 1
        return Values(low, high) if low <= high else self

    def __str__(self) -> str:
        if self.low == self.high:
            return f"{{{self.low:g}}}"
        left, right = "[" if self.low_in and not isinf(self.low) else "(", "]" if self.high_in and not isinf(self.high) else ")"
        return f"{left}{_shown(self.low)}, {_shown(self.high)}{right}"


def _shown(end: float) -> str:
    return "-∞" if end == -inf else "∞" if end == inf else f"{end:g}"


def stated(sign: str, value: float) -> Values:
    """The set that a number and its sign stand for."""
    return {"=": Values(value, value),
            ">=": Values(low=value), ">": Values(low=value, low_in=False),
            "<=": Values(high=value), "<": Values(high=value, high_in=False)}[sign]


def relation(source: Values, claim: Values) -> str:
    """The whole decision."""
    if source.inside(claim):
        return SUPPORTED
    if source.apart(claim):
        return CONTRADICTED
    return INSUFFICIENT


def counterexample(source: Values, claim: Values, step: float = 1.0) -> float | None:
    """A value that the source allows and the claim does not: the reason why the source does not establish the claim.

    Whether a value belongs to a set can only change at an end. So it is enough to try every end, one value beyond the
    outermost two, and one between each two neighbours. If none of them breaks the claim, none does.
    """
    ends = sorted({end for one in (source, claim) for end in (one.low, one.high) if not isinf(end)})
    beyond = [ends[-1] + step, ends[0] - step] if ends else []
    between = [(a + b) / 2 for a, b in zip(ends, ends[1:], strict=False)]
    return next((x for x in (*ends, *beyond, *between) if x in source and x not in claim), None)
