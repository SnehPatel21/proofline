"""When a number check has to keep quiet.

A typed check may refute a line, and no model can overrule it. Every case here is a true or an undecided line that an
earlier version refuted all the same. The kinds of mistake were found by running the checks alone over the claims of
VitaminC (Schuster, Fisch and Barzilay, 2021), which other people wrote and labelled. The sentences below are new ones.
"""
import pytest

from proofline import quantity as qty
from proofline.dates import intervals
from proofline.domains.resume import check
from proofline.evidence import read
from proofline.model import CONTRADICTED, SUPPORTED


def firm(line, *sources):
    record = read({f"e{i}": s for i, s in enumerate(sources, 1)}, [f"e{i}" for i, _ in enumerate(sources, 1)])
    return [c.reason_code for c in check(line, record) if c.verdict == CONTRADICTED and c.firm]


@pytest.mark.parametrize(("line", "source"), [
    ("Raised more than US $70 at the stall.", "The stall raised US $84."),                                          # words between a bound and its number
    ("Spent less than a 32% share on transport.", "Transport took a 28% share of the budget."),
    ("Coached players older than 15 years.", "The players coached were 17 years and 18 years old."),                # a comparison is a bound
    ("Hosted more than 225 guests.", "The retreat hosted 227 visitors and 19 speakers."),                           # the number that fits has another noun
    ("Organised a cup for fewer than 16 members.", "The cup had 14 clubs; the league has 28 members."),
    ("Ran the club for over 5 years.", "Took over 5 years to pass on the club, which has 30 members."),
    ("Worked with apprentices less than 25 years old.", "Worked with apprentices from 2019 to 2023."),              # an age is not a length of service
    ("The club won many cups in 60 years.", "In the 2016–17 season the club won the county cup."),
    ("Kept the record for 4 years and over 280 days.", "Kept the record for 4 years and 286 days."),
    ("The shop did not sell 20 cakes a day.", "The shop sold 14 cakes a day."),                                     # a denial turns the comparison round
    ("Opened the workshop 5 years ago.", "The workshop was open for 3 years."),                                     # a point in time and a length
    ("Served fewer than 60 lunches before 2018.", "In 2018 the kitchen served 75 lunches."),                        # another year, another count
    ("Counted 45 swifts in May.", "Counted 31 swifts in June."),
    ("Rated 7.05 out of 10 by visitors.", "Visitors rated the tour 7.05/10."),
    ("Raised $20 million for the hospice.", "The appeal raised $15–25 million for the hospice."),                   # a range holds everything between its ends
    ("Grew the choir to 35 singers.", "The choir has 35 voices and 4 singers on trial."),
    ("Drew exactly 9,800 visitors.", "The fair drew 9.800 visitors."),                                              # a full stop where others write a comma
    ("Is 178 cm tall and rows bow.", "The rower is 5 feet 10 inches tall."),
    ("Finished third of 40 runners.", "Finished in 31st place among 40 runners."),
])
def test_an_open_question_is_never_a_firm_refutation(line, source):
    assert not firm(line, source)


@pytest.mark.parametrize(("line", "source", "code"), [
    ("Baked 60 loaves every day.", "The kitchen baked 45 loaves every day.", "COUNT_MISMATCH"),
    ("Raised more than £900 for the hospice.", "The sale raised £640 for the hospice.", "VALUE_MISMATCH"),
    ("Kept the shop open for 5 years.", "Kept the shop open from March 2021 to February 2023.", "VALUE_MISMATCH"),
    ("Planted fewer than 30 trees.", "The group planted 48 trees.", "COUNT_MISMATCH"),
])
def test_the_checks_still_refute_what_the_record_rules_out(line, source, code):
    assert code in firm(line, source)


@pytest.mark.parametrize(("text", "value", "bound"), [
    ("raised more than US $70", 70, ">"), ("less than a 32% share", 32, "<"), ("£12.5 Million", 12.5e6, "="), ("35 crores", 35e7, "="), ("took over 5 years", 5 * 12, ">="),
])
def test_bounds_and_scales_as_people_write_them(text, value, bound):
    [q] = qty.extract(text)
    assert (q.value, q.bound) == (value, bound)


def test_two_parts_of_one_measurement_are_one_amount():
    assert [q.text for q in qty.extract("She is 5 feet 10 inches tall and has rowed for 2 years and 3 months.")] == ["5 feet 10 inches", "2 years and 3 months"]


def test_a_noun_that_is_not_a_plural_is_only_a_guess():
    assert [q.guessed for q in qty.extract("Of the reviews, 6 rate it highly and 14 reviews are mixed.")] == [True, False]


@pytest.mark.parametrize(("text", "found"), [("the 2015-16 season", ["2015-16"]), ("from 2010–12", ["2010–12"]), ("dated 2010-12", [])])
def test_a_season_covers_two_years(text, found):
    assert [text[i.start:i.end] for i in intervals(text)] == found


def test_a_satisfied_line_is_still_supported():
    record = read({"e1": "The stall raised US $84."}, ["e1"])
    assert {c.verdict for c in check("Raised more than US $70 at the stall.", record)} <= {SUPPORTED}
