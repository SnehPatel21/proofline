"""Arithmetic notes. They describe the sources and never the claim, so they are tested on sources alone."""
import pytest

from proofline.facts import compare, work_out


def notes(*docs):
    return " ".join(f.text for f in work_out({f"e{i}": d for i, d in enumerate(docs, 1)}))


@pytest.mark.parametrize(("source", "said"), [
    ("Queue time fell from 50 to 35 minutes.", "a decrease of 15 minutes, which is 30%"),
    ("Pass rate went from 60% to 75%.", "15 percentage points up, which is a relative change of 25%"),
    ("The import went from 90 seconds to 30 seconds.", "3 times as fast"),
    ("Kiln readings: 610, 640, 625 degC.", "average of 625 degC, a highest value of 640 degC and a lowest value of 610 degC"),
    ("There were 6 recipes. Each was baked twice in each of two ovens.", "There are still only 6 recipes."),
    ("The licence costs $300 per month.", "$3,600 a year"),
    ("Sync takes 2,500 ms.", "2.5 seconds"),
    ("Worked there from March 2024 to August 2024.", "6 months, counting both ends"),
    ("Handled 12 calls in the morning and 8 in the afternoon.", "20 calls together, if nothing is counted twice"),
    ("Processed 30 orders a day, five days a week.", "150 orders a week"), ("Volunteered 4 hours a week for 10 weeks.", "40 hours"),
    ("Fixed 45 of 60 bugs.", "45 of 60 is 75%"), ("Finished 4th of 52 runners.", "within the top 7.69%"),
    ("Worked with three other students on a kiosk.", "are 4 people"),
    ("Kiln pressure 10.8 bar. Alert limit 9.5, action limit 10.5, spec limit 12.", "10.8 bar is above the alert limit of 9.5, above the action limit of 10.5, below the spec limit of 12"),
])
def test_notes_do_the_arithmetic(source, said):
    assert said in notes(source)


def test_overlap_and_gaps_are_spelled_out():
    assert "cover 12 different months. They overlap for 3 months" in notes("Bakery, January 2022 to December 2022.", "Market stall, October 2022 to December 2022.")
    assert "cover 6 different months. They do not overlap. Between them is a gap of 2 months." in notes("Bakery, January 2022 to March 2022. Market stall, June 2022 to August 2022.")


def test_an_amended_reading_is_left_out_but_its_replacement_is_not():
    said = notes("Kiln readings: 610, 690, 640, 625 degC. The 690 reading was later marked AMENDED and replaced by 645.")
    assert "Leaving out 690, which the source marks as amended, the 3 values 610, 640, 625 degC" in said and "a highest value of 640 degC" in said


def test_a_total_and_its_parts_are_not_averaged_or_added_again():
    said = notes("The suite has 48 tests: 30 unit tests and 18 integration tests.")
    assert "average" not in said and "together" not in said


def test_two_separate_figures_are_not_a_trend():
    """A median and a maximum in one sentence are not a before and an after."""
    assert "increase" not in notes("Median wait is 4 minutes. The longest wait was 31 minutes.")


def test_nonsense_totals_and_ugly_conversions_are_left_out():
    assert "together" not in notes("Old press: 900 sheets. New press: 1,400 sheets.")
    assert "hours" not in notes("The queue took 40 minutes.")


@pytest.mark.parametrize(("claim", "said"), [
    ("Shrank it to under 200 KB.", ["640 KB is not less than 200 KB.", "185 KB is less than 200 KB."]),
    ("Shrank it to about 180 KB.", ["640 KB is not about 180 KB.", "185 KB is about 180 KB."]),
    ("Shrank it to 185 KB.", []),
])
def test_comparisons_are_answered_whichever_way_they_come_out(claim, said):
    assert [f.text for f in compare(claim, {"e1": "The bundle went from 640 KB to 185 KB."})] == said


def test_every_note_points_into_its_source():
    docs = {"a": "Queue time fell from 50 to 35 minutes.", "b": "Open from March 2024 to August 2024."}
    assert all(0 <= f.start < f.end <= len(docs[f.source]) for f in work_out(docs))
