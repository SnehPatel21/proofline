"""The comparison of a stated number with a claimed one.

The expected answers do not come from the code under test. A set is written here as a plain question about one value
("is it 40 or more?"), and the answer is found by asking it about every value that can matter: each end, a point in every
gap between two ends, and one beyond either side. Between two neighbouring ends no answer can change, so nothing is missed.

PROOFLINE_BOUNDS names another module to test in place of proofline.bounds. Whoever wants to know whether they understand
the engine can write their own and run this file against it.
"""
import importlib
import os
from math import inf

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from proofline import quantity as qty
from proofline.engine import verify
from proofline.model import CONTRADICTED, INSUFFICIENT, SUPPORTED

engine = importlib.import_module(os.environ.get("PROOFLINE_BOUNDS", "proofline.bounds"))
MEANS = {"=": lambda x, v: x == v, ">=": lambda x, v: x >= v, ">": lambda x, v: x > v, "<=": lambda x, v: x <= v, "<": lambda x, v: x < v}


def points(*ends):
    """One value for every stretch on which no answer can change."""
    ends = sorted(set(ends))
    return [ends[0] - 1, *ends, *((a + b) / 2 for a, b in zip(ends, ends[1:], strict=False)), ends[-1] + 1]


def expected(source, claim, values):
    """The three rules, read out loud: does the claim hold for all values the source allows, for none of them, or for some?"""
    held = [claim(x) for x in values if source(x)]
    assert held, "the source has to allow something"
    return SUPPORTED if all(held) else INSUFFICIENT if any(held) else CONTRADICTED


# --- the engine --------------------------------------------------------------------------------------------------

REVIEW = [      # found by a reviewer on 31 December 2026: v0.3 called four of these five supported
    ("at least 40", "exactly 30", CONTRADICTED), ("at least 40", "exactly 40", INSUFFICIENT), ("at least 40", "more than 40", INSUFFICIENT),
    ("40 to 60", "more than 40", INSUFFICIENT), ("at most 40", "exactly 50", CONTRADICTED),
]
BY_HAND = [
    ((">=", 40), ("=", 30), CONTRADICTED), ((">=", 40), ("=", 40), INSUFFICIENT), ((">=", 40), (">", 40), INSUFFICIENT), ((">=", 40), (">=", 40), SUPPORTED), ((">=", 40), (">", 39), SUPPORTED),
    ((">=", 40), ("<", 40), CONTRADICTED), ((">=", 40), ("<=", 40), INSUFFICIENT), ((">=", 40), (">=", 41), INSUFFICIENT),
    ((">", 40), (">=", 40), SUPPORTED), ((">", 40), (">", 40), SUPPORTED), ((">", 40), ("=", 40), CONTRADICTED), ((">", 40), ("<=", 40), CONTRADICTED), ((">", 40), ("=", 41), INSUFFICIENT),
    (("=", 40), ("=", 40), SUPPORTED), (("=", 40), (">", 40), CONTRADICTED), (("=", 40), (">=", 40), SUPPORTED), (("=", 40), ("<", 40), CONTRADICTED), (("=", 40), ("<=", 40), SUPPORTED),
    (("<=", 40), ("=", 50), CONTRADICTED), (("<=", 40), ("=", 40), INSUFFICIENT), (("<=", 40), ("<", 40), INSUFFICIENT), (("<=", 40), ("<=", 50), SUPPORTED), (("<=", 40), (">", 40), CONTRADICTED),
    (("<", 40), ("<=", 40), SUPPORTED), (("<", 40), ("=", 40), CONTRADICTED), (("<", 40), (">=", 40), CONTRADICTED), (("<", 40), (">=", 39), INSUFFICIENT),
]


@pytest.mark.parametrize(("source", "claim", "answer"), BY_HAND)
def test_the_answers_worked_out_by_hand(source, claim, answer):
    assert engine.relation(engine.stated(*source), engine.stated(*claim)) == answer


@settings(max_examples=2000, deadline=None)
@given(st.sampled_from(sorted(MEANS)), st.integers(-50, 50), st.sampled_from(sorted(MEANS)), st.integers(-3, 3))
def test_one_limit_against_another(sign, value, claimed, distance):
    """The claimed number lies at most three away, because everything that can go wrong goes wrong at the ends."""
    other = value + distance
    answer = expected(lambda x: MEANS[sign](x, value), lambda x: MEANS[claimed](x, other), points(value, other))
    assert engine.relation(engine.stated(sign, value), engine.stated(claimed, other)) == answer


ends = st.tuples(st.integers(-20, 20), st.integers(0, 8), st.booleans(), st.booleans())


@settings(max_examples=2000, deadline=None)
@given(ends, ends)
def test_one_range_against_another(first, second):
    """Both ends open or closed, one inside the other, side by side, or touching in one point."""
    sets, asked = [], []
    for low, width, low_in, high_in in (first, second):
        assume(width or low_in and high_in)
        high = low + width
        sets.append(engine.Values(low, high, low_in, high_in))
        asked.append(lambda x, low=low, high=high, low_in=low_in, high_in=high_in: (x >= low if low_in else x > low) and (x <= high if high_in else x < high))
    values = points(first[0], first[0] + first[1], second[0], second[0] + second[1])
    assert engine.relation(*sets) == expected(*asked, values)
    for one, question in zip(sets, asked, strict=True):
        assert [x in one for x in values] == [question(x) for x in values]


@settings(max_examples=1000, deadline=None)
@given(st.sampled_from(sorted(MEANS)), st.integers(0, 50), st.sampled_from(sorted(MEANS)), st.integers(-3, 3))
def test_things_that_come_whole(sign, value, claimed, distance):
    """More than 40 people are at least 41, and fewer than 41 are at most 40."""
    other = value + distance
    answer = expected(lambda x: MEANS[sign](x, value), lambda x: MEANS[claimed](x, other), range(min(value, other) - 2, max(value, other) + 3))
    assert engine.relation(engine.stated(sign, value).whole(), engine.stated(claimed, other).whole()) == answer


@settings(max_examples=1000, deadline=None)
@given(st.sampled_from(sorted(MEANS)), st.integers(-50, 50), st.sampled_from(sorted(MEANS)), st.integers(-3, 3))
def test_a_claim_that_is_not_established_comes_with_a_value_that_breaks_it(sign, value, claimed, distance):
    source, claim = engine.stated(sign, value), engine.stated(claimed, value + distance)
    broken = engine.counterexample(source, claim)
    assert (broken is None) == (engine.relation(source, claim) == SUPPORTED)
    assert broken is None or broken in source and broken not in claim


def test_a_set_that_holds_nothing_is_refused():
    for ends in ((2, 1), (1, 1, False, True), (1, 1, True, False)):
        with pytest.raises(ValueError):
            engine.Values(*ends)
    assert engine.Values() == engine.Values(-inf, inf) and 0 in engine.Values()


def test_a_set_can_be_read():
    assert [str(engine.stated(sign, 40)) for sign in ("=", ">=", ">", "<=", "<")] == ["{40}", "[40, ∞)", "(40, ∞)", "(-∞, 40]", "(-∞, 40)"]
    assert str(engine.Values(40, 60)) == "[40, 60]"


# --- from the words to the set -------------------------------------------------------------------------------------

SAID = {
    "=": ["{} {}", "exactly {} {}", "precisely {} {}"], ">=": ["at least {} {}", "{} or more {}", "no fewer than {} {}", "a minimum of {} {}", "{}+ {}"],
    ">": ["more than {} {}", "over {} {}", "above {} {}", "upwards of {} {}"], "<=": ["at most {} {}", "up to {} {}", "no more than {} {}", "{} or fewer {}", "a maximum of {} {}"],
    "<": ["fewer than {} {}", "under {} {}", "less than {} {}", "below {} {}"],
}


def number(phrase, value, things="support tickets"):
    said, = qty.extract(f"Handled {phrase.format(value, things)} per week.")
    return said


@pytest.mark.parametrize(("sign", "phrase"), [(sign, phrase) for sign, phrases in SAID.items() for phrase in phrases])
def test_every_wording_stands_for_its_set(sign, phrase):
    assert qty.allowed(number(phrase, 40)) == engine.stated(sign, 40)


@pytest.mark.parametrize("phrase", ["40 to 60 {}", "between 40 and 60 {}", "40-60 {}", "40–60 {}"])
def test_a_range_holds_both_its_ends(phrase):
    said = qty.extract(f"Handled {phrase.format('support tickets')} per week.")
    assert said and all(qty.allowed(q) == engine.Values(40, 60) for q in said)


phrases = st.sampled_from([(sign, phrase) for sign, phrases in sorted(SAID.items()) for phrase in phrases])
PLAIN = "{} {}"


def told_shorter(number, of):
    """Is it the other number with its last digits rounded away, as 200 is 199?"""
    zeros = len(str(number)) - len(str(number).rstrip("0"))
    return zeros > 0 and number != of and round(of, -zeros) == number


@settings(max_examples=1500, deadline=None)
@given(phrases, st.integers(20, 400), phrases, st.integers(-3, 3), st.sampled_from(["support tickets", "visitors", "cakes"]))
def test_sentences_are_compared_by_what_they_allow(source, value, claim, distance, things):
    """The same three rules from end to end: two sentences in, one answer out. Two plain numbers may also differ by rounding."""
    other = value + distance
    answers = {expected(lambda x: MEANS[source[0]](x, value), lambda x: MEANS[claim[0]](x, other), points(value, other))}
    if source[1] == claim[1] == PLAIN:
        answers |= {SUPPORTED} if told_shorter(other, value) else {INSUFFICIENT} if told_shorter(value, other) else set()
    assert qty.relation(number(claim[1], other, things), number(source[1], value, things)) in answers


# --- what a visitor sees -------------------------------------------------------------------------------------------

def found(source, claim):
    decision = verify({"domain": "resume", "proposal": f"Handled {claim} support tickets per week.",
                       "evidence": {"e1": f"Handled {source} support tickets per week."}, "citations": ["e1"]})
    return decision, [c for c in decision.claims if c.reason_code != "NO_OBJECTION"]


@pytest.mark.parametrize(("source", "claim", "answer"), REVIEW)
def test_the_five_cases_of_the_review(source, claim, answer):
    decision, findings = found(source, claim)
    assert [c.verdict for c in findings] == [answer] and decision.verdict == answer


def test_the_reason_names_a_value_that_breaks_the_claim():
    _, (finding,) = found("at least 40", "exactly 40")
    assert finding.reason_code == "QUANTITY_LEFT_OPEN" and "41" in finding.explanation


def test_a_plain_number_may_be_told_with_fewer_digits_but_not_with_more():
    def plain(claim, source):
        return qty.relation(*(qty.extract(f"Reached {n} readers.")[0] for n in (claim, source)))
    assert plain("1.5 million", "1,486,000") == SUPPORTED
    assert plain("exactly 1.5 million", "1,486,000") == CONTRADICTED
    assert plain("at least 1.5 million", "1,486,000") == CONTRADICTED
    assert plain("1,486,000", "1.5 million") == INSUFFICIENT
    assert plain("1,300,000", "1.5 million") == CONTRADICTED


def test_about_is_a_range_and_not_a_number():
    def said(claim, source):
        return qty.relation(*(qty.extract(f"Baked {n} cakes.")[0] for n in (claim, source)))
    assert said("about 40", "42") == said("about 40", "about 40") == said("more than 30", "about 40") == SUPPORTED
    assert said("exactly 40", "about 40") == said("more than 39", "about 40") == INSUFFICIENT
    assert said("about 40", "50") == said("more than 50", "about 40") == CONTRADICTED
