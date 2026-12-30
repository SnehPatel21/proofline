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


def test_overlapping_jobs_count_once_and_gaps_show():
    jobs = [*intervals("January 2023 to December 2023"), *intervals("July 2023 to December 2023")]
    assert union_months(jobs) == 12
    split = [*intervals("March 2021 to August 2021"), *intervals("January 2022 to June 2022")]
    assert (union_months(split), gap_months(split)) == (12, 4)
