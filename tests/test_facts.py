"""Arithmetic notes. They describe the sources and never the claim, so they are tested on sources alone."""
import pytest

from proofline.facts import compare, work_out


def notes(*docs):
    return " ".join(f.text for f in work_out({f"e{i}": d for i, d in enumerate(docs, 1)}))


@pytest.mark.parametrize(("source", "said"), [
    ("Queue time fell from 50 to 35 minutes.", "a decrease of 15 minutes, which is 30%"),
    ("A round took 90 minutes. Since then it takes an hour.", "a decrease of 30 minutes, which is 33.33%"),
    ("Pass rate went from 60% to 75%.", "15 percentage points up, which is a relative change of 25%"),
    ("The import went from 90 seconds to 30 seconds.", "3 times as fast"),
    ("Kiln readings: 610, 640, 625 degC.", "average of 625 degC, a highest value of 640 degC and a lowest value of 610 degC"),
    ("There were 6 recipes. Each was baked twice in each of two ovens.", "There are still only 6 recipes."),
    ("The licence costs $300 per month.", "$3,600 a year"),
    ("Sync takes 2,500 ms.", "2.5 seconds"),
    ("Worked there from March 2024 to August 2024.", "6 months, counting both ends"),
    ("Baker, March 2021 to February 2023.", "24 months, counting both ends, or 23 from one to the other. That is 2 full years."),
    ("At the front desk since May 2021 (it is now May 2024).", "May 2021 to May 2024 is 37 months, counting both ends, or 36 from one to the other. That is 3 full years and at most 1 month."),
    ("Kept bees from May 2019 to July 2022.", "That is 3 full years and 2 to 3 months."),
    ("60 pupils, there were 40 when I started.", "From 40 to 60 is an increase of 20, which is 50%"),                                # the old value is told last
    ("Sold 150 tickets this year and 120 the year before.", "From 120 to 150 is an increase of 30, which is 25%"),
    ("We finished third of eight last season, and sixth the year before.", "a rise from sixth to third, by 3 places"),
    ("The choir fell from first to fourth place.", "a fall from first to fourth, by 3 places"),
    ("Handled 12 calls in the morning and 8 in the afternoon.", "20 calls together, if nothing is counted twice"),
    ("Processed 30 orders a day, five days a week.", "150 orders a week"), ("Volunteered 4 hours a week for 10 weeks.", "40 hours"),
    ("Fixed 45 of 60 bugs.", "45 of 60 is 75%"), ("Finished 4th of 52 runners.", "within the top 7.69%"),
    ("Worked with three other students on a kiosk.", "are 4 people"),
    ("Breakages went from 6 in 100 to 2 in 100.", "4 percentage points down, which is a relative change of 66.67%"), ("Rebuilt the index, 12 s to 3 s.", "is 4 times as fast"),
    ("Made the masks for three operas, 4 nights each.", "three operas x 4 nights is 12 nights in total. That counts every repeat. There are still only three operas."),
    ("Six volunteers packed 40 boxes each.", "six volunteers x 40 boxes is 240 boxes in total."),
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


@pytest.mark.parametrize("source", [
    "Second in the relay, fourth in the long jump.", "I came third and my sister came first.", "Shifted from first to third gear.", "In my second year I came third.",
])
def test_two_places_are_not_always_a_rise(source):
    assert not notes(source)


def test_two_separate_figures_are_not_a_trend():
    """A median and a maximum in one sentence are not a before and an after."""
    assert "increase" not in notes("Median wait is 4 minutes. The longest wait was 31 minutes.")


def test_an_age_is_part_of_no_sum():
    assert "17" not in notes("Paper round since I was 17. Papers per morning: 40, later 60.") and "together" not in notes("Rebuilt the index, 12 s to 3 s.")


def test_nonsense_totals_and_ugly_conversions_are_left_out():
    assert "together" not in notes("Old press: 900 sheets. New press: 1,400 sheets.")
    assert "hours" not in notes("The queue took 40 minutes.")
    assert "a decrease of 1 hour," in notes("The round went from 3 hours to 2 hours.")


@pytest.mark.parametrize(("claim", "said"), [
    ("Shrank it to under 200 KB.", ["640 KB is not less than 200 KB.", "185 KB is less than 200 KB."]),
    ("Shrank it to about 180 KB.", ["640 KB is not about 180 KB.", "185 KB is about 180 KB."]),
    ("Shrank it to 185 KB.", []),
])
def test_comparisons_are_answered_whichever_way_they_come_out(claim, said):
    assert [f.text for f in compare(claim, {"e1": "The bundle went from 640 KB to 185 KB."})] == said


@pytest.mark.parametrize(("claim", "said"), [("The shelf is 4 cm deep.", ["40 mm is 4 cm."]), ("The shelf is 40 cm deep.", ["40 mm is 4 cm."]), ("The shelf is 40 mm deep.", [])])
def test_a_length_is_restated_in_the_unit_of_the_claim(claim, said):
    assert [f.text for f in compare(claim, {"e1": "Shelf, 40 mm deep."})] == said


@pytest.mark.parametrize(("claim", "source", "said"), [
    ("Waters the greenhouse every Friday.", "I water the greenhouse on Fridays.", "\u201con Fridays\u201d means every Friday, once a week."),
    ("Runs a weekly chess evening.", "Chess evening on Mondays.", "\u201con Mondays\u201d means every Monday, once a week."),
    ("Runs a monthly chess evening.", "Chess evening on Mondays.", "\u201con Mondays\u201d means every Monday, once a week."),
    ("Took calls in two languages.", "Danish and Dutch calls all morning.", "Danish and Dutch are 2 languages."),
    ("Took calls in three languages.", "Danish and Dutch calls all morning.", "Danish and Dutch are 2 languages."),        # said whether it helps the claim or not
])
def test_ways_of_saying_the_same_are_spelled_out(claim, source, said):
    assert said in [f.text for f in compare(claim, {"e1": source})]


def test_every_note_points_into_its_source():
    docs = {"a": "Queue time fell from 50 to 35 minutes.", "b": "Open from March 2024 to August 2024."}
    assert all(0 <= f.start < f.end <= len(docs[f.source]) for f in work_out(docs))
