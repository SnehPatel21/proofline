"""The generated pairs of limits. The full suite runs with `proofline boundaries`, here a part of it does."""
from collections import Counter
from itertools import islice

import pytest

from proofline.boundaries import LIMITS, RANGES, THINGS, answer, expected, pairs, statements


def test_every_wording_meets_every_other_and_every_answer_occurs():
    every = list(pairs())
    kinds = {*LIMITS, "range"}
    assert len(every) > 10_000
    assert {kinds for kinds, *_ in every} == {f"{a} / {b}" for a in kinds for b in kinds}
    assert all(n > 2_000 for n in Counter(answer for *_, answer, _ in every).values())


def one(kind: str, value: int, wide=None):
    unit = THINGS[0][2]
    return next(s for s in statements(unit, value, wide) if s.kind == kind)


@pytest.mark.parametrize("source, claim, whole, answer", [
    # The five from the review of v0.3, by the counting that the whole suite rests on.
    (one("at least", 40), one("exactly", 30), True, "contradicted"), (one("at least", 40), one("exactly", 40), True, "insufficient"),
    (one("at least", 40), one("more than", 40), True, "insufficient"), (one("range", 0, (40, 60)), one("more than", 40), True, "insufficient"),
    (one("at most", 40), one("exactly", 50), True, "contradicted"),
    # What comes whole has no value between 40 and 41, and minutes do.
    (one("more than", 40), one("at least", 41), True, "supported"), (one("more than", 40), one("at least", 41), False, "insufficient"),
    (one("less than", 41), one("more than", 40), True, "contradicted"), (one("less than", 41), one("more than", 40), False, "insufficient"),
])
def test_the_expected_answers_come_from_counting(source, claim, whole, answer):
    assert expected(source, claim, whole) == answer


def test_the_checks_agree_with_the_counting():
    wrong = [(source, line, wanted, given) for _, source, line, wanted, _ in islice(pairs(), 0, None, 19) if (given := answer(source, line)) != wanted]
    assert not wrong, wrong[:5]
    assert len(RANGES) == 2
