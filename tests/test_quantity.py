import pytest
from hypothesis import given
from hypothesis import strategies as st

from proofline import quantity as qty
from proofline.dates import gap_months, intervals, union_months
from proofline.text import stem


def one(text):
    found = qty.extract(text)
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize(("text", "value", "dimension"), [
    ("Fourteen months of work", 14, "calendar"), ("two years", 24, "calendar"), ("Four additional months", 4, "calendar"),
    ("1,500 ms", 1.5, "time"), ("half an hour", 1800, "time"), ("2 TB", 2e12, "bytes"), ("350 kPa", 350_000, "pressure"),
    ("$14,400", 14400, "usd"), ("INR 80,000", 80000, "inr"), ("10 percentage points", 10, "points"), ("over 450 replies", 450, "count"),
    ("$2.3 M", 2_300_000, "usd"), ("€3 k", 3000, "eur"), ("£4 bn", 4e9, "gbp"), ("$2 M&M's", 2, "usd"),         # sweets for two dollars
])
def test_values_and_units(text, value, dimension):
    q = one(text)
    assert (q.value, q.dimension) == (pytest.approx(value), dimension)


@pytest.mark.parametrize("text", ["BLR-01", "on 8 March 2026", "at 08:55", "In 2023, we met", "2026-03-10T14:00:00+05:30", "e1"])
def test_identifiers_and_dates_are_not_counts(text):
    assert qty.extract(text) == []


def test_a_number_keeps_the_noun_it_counts():
    assert one("45 distinct benchmark scenarios").noun == "scenario"
    assert one("12 request profiles").noun == stem("profiles")


def test_repeated_design_multiplies_and_names_its_arithmetic():
    text = "Five scenarios. Each was repeated three times for each of three configurations."
    product = qty.derived(qty.extract(text), text)[0]
    assert product.value == 45 and product.derivation == "Five x three x three"


def test_partial_products_are_not_offered():
    text = "Five scenarios. Each was repeated three times for each of three configurations."
    assert [q.value for q in qty.derived(qty.extract(text), text)] == [45]


def test_shared_unit_and_range():
    a, b = qty.extract("from 40 to 10 minutes")
    assert (a.value, b.value) == (2400, 600)
    low, high = qty.extract("between 60% and 85% of requests")
    assert qty.satisfies(one("at least 60%"), low) and not qty.satisfies(one("at least 85%"), high)
    assert not qty.satisfies(one("85%"), high)


@given(st.integers(1, 5000), st.integers(1, 5000))
def test_relative_change_always_uses_the_earlier_value(before, after):
    move, = qty.changes(f"The queue went from {before} ms to {after} ms.")
    assert move.relative == pytest.approx((after - before) / before * 100)


@given(st.integers(0, 999_999))
def test_thousands_separators_do_not_change_a_number(n):
    assert one(f"{n:,} records").value == one(f"{n} records").value == n


def test_a_count_that_looks_like_a_year_is_still_a_count():
    assert one("served 2000 users").value == 2000
    assert qty.extract("since 2023 at the same firm") == []


@pytest.mark.parametrize(("text", "months"), [
    ("Sep 2024 to Jan. 2025", 5), ("5 May 2023 – 28 July 2023", 3), ("March to June 2025", 4),
    ("Started at the bakery on 3 February 2025 and left on 28 November 2025.", 10),
    ("Usher since May 2022, now it is April 2023.", 12), ("Usher since May 2022 (it is now October 2022).", 6),
    ("Pastry cook from May 2021 until the hotel shut in October 2021.", 6), ("Lamplighter, 2018 till they put in sensors in 2020.", 36), ("Late shifts from June 2020 to August 2020.", 3),
])
def test_periods_are_read_however_they_are_written(text, months):
    span, = intervals(text)
    assert span.months == months


@pytest.mark.parametrize(("text", "values"), [
    ("410, 398 and 405 degC", 3), ("-12 degC overnight", 1), ("2.5 million rows", 1), ("two thirds of members", 1),
])
def test_lists_signs_multipliers_and_fractions(text, values):
    assert len(qty.extract(text)) == values
    assert one("2.5 million rows").value == 2_500_000 and one("-12 degC").value == -12


@pytest.mark.parametrize(("text", "rank", "field"), [
    ("Came fourth of ten in the pub quiz.", 4, 10), ("Placed 2nd of 14.", 2, 14), ("5th out of 60", 5, 60),
])
def test_a_place_in_a_field_is_a_rank_and_not_a_share(text, rank, field):
    found = {q.dimension: q.value for q in qty.extract(text)}
    assert found == {"rank": rank, "count": field}


def test_the_first_of_twenty_workshops_is_no_rank():
    assert [(q.dimension, q.value) for q in qty.extract("Gave the first of 20 workshops.")] == [("count", 20)]


def test_named_languages_can_be_counted():
    assert qty.languages("Took calls in Danish and Dutch.").value == 2 and qty.languages("Speaks Danish, Dutch and Welsh.").value == 3
    assert qty.languages("Took calls in Danish.") is None


def test_overlapping_jobs_count_once_and_gaps_show():
    jobs = [*intervals("January 2023 to December 2023"), *intervals("July 2023 to December 2023")]
    assert union_months(jobs) == 12
    split = [*intervals("March 2021 to August 2021"), *intervals("January 2022 to June 2022")]
    assert (union_months(split), gap_months(split)) == (12, 4)


@pytest.mark.parametrize(("text", "before", "after"), [
    ("The oven needed 40 minutes to heat up. Since I cleaned the burners it needs 25.", "40 minutes", "25 minutes"),
    ("Paper cost the office 300 euros a month. Since we send invoices by email it costs 120.", "300 euros", "120 euros"),
    ("A parcel took 6 days to arrive. With the new carrier it takes 2.", "6 days", "2 days"),
    ("The van used to use 12 litres on the way. With the new tyres it uses 9.", "12 litres", "9 litres"),
    ("I paid 90 euros a month. With the student rate I pay 40.", "90 euros", "40 euros"),
    ("We carried 40 boxes a day. Since we have a trolley, we carry 90.", "40", "90"),
    ("Setting up the hall took an hour. Now that the chairs are numbered, it takes 20 minutes.", "an hour", "20 minutes"),
])
def test_one_thing_told_twice_is_a_before_and_an_after(text, before, after):
    """The same verb in the past and then in the present, about "it". The second number often leaves out its unit."""
    [move] = qty.changes(text)
    assert (move.before.shown, move.after.shown) == (before, after) and move.before.dimension == move.after.dimension


@pytest.mark.parametrize("text", ["The tour moved from June 2020 to August 2020.", "Opened in 2018. Until the flood in 2020 I ran the café."])
def test_two_dates_are_not_always_a_period(text):
    assert intervals(text) == []


@pytest.mark.parametrize(("text", "share"), [
    ("Breakages: 6 in 100 cups.", 6), ("One in five seeds came up.", 20), ("Nine in every ten letters arrived.", 90), ("2 in 1,000 bolts were short.", 0.2),
])
def test_three_in_a_hundred_is_a_share(text, share):
    assert [(q.dimension, round(q.value, 6)) for q in qty.extract(text)] == [("percent", share)]


@pytest.mark.parametrize("text", ["Mended 3 in 10 minutes.", "Sold 4 in 2020.", "Played in groups of 3 in 5 rooms.", "Ran 12 in 10 towns.", "Moved in 3 days."])
def test_other_pairs_with_in_are_no_share(text):
    assert not any(q.dimension == "percent" for q in qty.extract(text))


@pytest.mark.parametrize(("text", "before", "after"), [
    ("Sorted the shelves again, 12 min to 5 min.", "12 min", "5 min"), ("Boot time 48 s -> 19 s.", "48 s", "19 s"), ("Queue: 40 minutes → 15", "40 minutes", "15 minutes"), ("Typos 14 -> 3 per page.", "14", "3"),
    ("Broken cups went from 6 in 100 to 2 in 100.", "6 in 100", "2 in 100"), ("Paper bill, £90 to £35.", "£90", "£35"),
])
def test_notes_leave_out_the_from(text, before, after):
    [move] = qty.changes(text)
    assert (move.before.shown, move.after.shown) == (before, after)


@pytest.mark.parametrize("text", ["Open 9 to 5.", "Won the final 3 to 2.", "It takes 5 to 10 minutes.", "Boil for 8 to 12 min."])
def test_hours_scores_and_ranges_are_no_change(text):
    assert qty.changes(text) == []


@pytest.mark.parametrize("text", ["Choir since I was 14.", "Rowing since the age of 11.", "I am 23.", "When she was 12, she won it."])
def test_an_age_counts_nothing(text):
    assert qty.extract(text) == []


@pytest.mark.parametrize("text", [
    "The train took 40 minutes. The bus takes 25.",
    "The train took 40 minutes. From the station it takes 25 to walk.",      # nothing says that anything changed
    "The first test took 50 minutes. The second takes 35.",
    "The course cost 300 euros. The exam costs 120.",
    "My old flat was 20 square metres. The kitchen is 8 square metres.",
    "The workshop lasted 3 hours. With a break it is held every 2 hours.",
    "I baked 12 loaves on Monday. With my brother I bake pizza for 30 guests.",
])
def test_two_things_are_no_before_and_after(text):
    assert qty.changes(text) == []


@pytest.mark.parametrize(("text", "minutes"), [("It takes an hour.", [60]), ("Made the round an hour faster.", [60]), ("Answers within a minute.", [1]), ("Three calls an hour, for two hours.", [120]), ("The shop is an hour away.", []), ("Took an hour and a half.", [90])])
def test_an_hour_is_a_length_of_time_and_sometimes_a_rate(text, minutes):
    assert [q.value / 60 for q in qty.extract(text) if q.dimension == "time"] == minutes
