"""The time window a request asks for. The clock says Tuesday 14 July 2026, 09:30 plant time, unless a test sets another one.

A window is only given when every time word in the request is accounted for. The long list of phrases that end in a
question matters most here: each of them once produced some nearby window without a word of warning.
"""
from datetime import datetime, timedelta, timezone

import pytest

from proofline.domains.keel_time import Plant, fixed_offset, lateness, minutes, window

IST = timezone(timedelta(hours=5, minutes=30))
SHIFTS = {name: (minutes(a), minutes(b)) for name, a, b in [("night", "22:00", "06:00"), ("day", "06:00", "14:00"), ("evening", "14:00", "22:00")]}


def plant(day="2026-07-14 09:30", **changes):
    return Plant(**{"clock": moment(day), "zone": IST, "shifts": SHIFTS} | changes)


def moment(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=IST)


def table(text):
    return [tuple(part.strip() for part in line.split("|")) for line in text.strip().splitlines()]


SETTLED = """
from 22:00 on 12 July 2026 to 06:00 on 13 July 2026                            | 2026-07-12 22:00 > 2026-07-13 06:00
between 22:00 yesterday and 06:00 today                                        | 2026-07-13 22:00 > 2026-07-14 06:00
from 16:00 to 24:00 on 12 July 2026                                            | 2026-07-12 16:00 > 2026-07-13 00:00
from 00:00 to 24:00 on 12 July 2026                                            | 2026-07-12 00:00 > 2026-07-13 00:00
the day before yesterday                                                       | 2026-07-12 00:00 > 2026-07-13 00:00
since yesterday                                                                | 2026-07-13 00:00 > 2026-07-14 09:30
since 1 July 2026                                                              | 2026-07-01 00:00 > 2026-07-14 09:30
from 10 July to 12 July 2026                                                   | 2026-07-10 00:00 > 2026-07-13 00:00
between 10 and 12 July 2026                                                    | 2026-07-10 00:00 > 2026-07-13 00:00
from 10 July 2026 to 12 July 2026                                              | 2026-07-10 00:00 > 2026-07-13 00:00
10-12 July 2026                                                                | 2026-07-10 00:00 > 2026-07-13 00:00
July 10-12, 2026                                                               | 2026-07-10 00:00 > 2026-07-13 00:00
July 10 to July 12                                                             | 2026-07-10 00:00 > 2026-07-13 00:00
from 2 pm to 4 pm yesterday                                                    | 2026-07-13 14:00 > 2026-07-13 16:00
from 14:00 to 16:00 yesterday                                                  | 2026-07-13 14:00 > 2026-07-13 16:00
14:00-16:00 yesterday                                                          | 2026-07-13 14:00 > 2026-07-13 16:00
yesterday 14:00 to 16:00                                                       | 2026-07-13 14:00 > 2026-07-13 16:00
yesterday, 14:00–16:00                                                         | 2026-07-13 14:00 > 2026-07-13 16:00
from 02:00Z to 04:00Z on 12 July 2026                                          | 2026-07-12 07:30 > 2026-07-12 09:30
from 02:00 to 04:00 UTC+02:00 on 12 July 2026                                  | 2026-07-12 05:30 > 2026-07-12 07:30
from 02:00 to 04:00 UTC on 12 July 2026                                        | 2026-07-12 07:30 > 2026-07-12 09:30
from 02:00 to 04:00 plant time on 12 July 2026                                 | 2026-07-12 02:00 > 2026-07-12 04:00
the night shift of July 10, 2026                                               | 2026-07-10 22:00 > 2026-07-11 06:00
the night shift on 10th July 2026                                              | 2026-07-10 22:00 > 2026-07-11 06:00
the night shift on 2026-07-10                                                  | 2026-07-10 22:00 > 2026-07-11 06:00
the night shift on 10 July 2026                                                | 2026-07-10 22:00 > 2026-07-11 06:00
last six hours                                                                 | 2026-07-14 03:30 > 2026-07-14 09:30
last hour                                                                      | 2026-07-14 08:30 > 2026-07-14 09:30
past week                                                                      | 2026-07-07 09:30 > 2026-07-14 09:30
previous month                                                                 | 2026-06-01 00:00 > 2026-07-01 00:00
last 90 minutes                                                                | 2026-07-14 08:00 > 2026-07-14 09:30
last 30 days                                                                   | 2026-06-14 09:30 > 2026-07-14 09:30
last 24 hours                                                                  | 2026-07-13 09:30 > 2026-07-14 09:30
the last twenty-four hours                                                     | 2026-07-13 09:30 > 2026-07-14 09:30
past day                                                                       | 2026-07-13 09:30 > 2026-07-14 09:30
today                                                                          | 2026-07-14 00:00 > 2026-07-15 00:00
this week                                                                      | 2026-07-13 00:00 > 2026-07-14 09:30
last week                                                                      | 2026-07-06 00:00 > 2026-07-13 00:00
this month                                                                     | 2026-07-01 00:00 > 2026-07-14 09:30
last month                                                                     | 2026-06-01 00:00 > 2026-07-01 00:00
12 Jul 2026                                                                    | 2026-07-12 00:00 > 2026-07-13 00:00
2026-07-12                                                                     | 2026-07-12 00:00 > 2026-07-13 00:00
July 12, 2026                                                                  | 2026-07-12 00:00 > 2026-07-13 00:00
since 06:00 today                                                              | 2026-07-14 06:00 > 2026-07-14 09:30
since 06:00                                                                    | 2026-07-14 06:00 > 2026-07-14 09:30
so far today                                                                   | 2026-07-14 00:00 > 2026-07-15 00:00
last night                                                                     | 2026-07-13 22:00 > 2026-07-14 06:00
this shift                                                                     | 2026-07-14 06:00 > 2026-07-14 14:00
the current shift                                                              | 2026-07-14 06:00 > 2026-07-14 14:00
the last shift                                                                 | 2026-07-13 22:00 > 2026-07-14 06:00
the current day shift                                                          | 2026-07-14 06:00 > 2026-07-14 14:00
the last day shift                                                             | 2026-07-13 06:00 > 2026-07-13 14:00
the evening shift                                                              | 2026-07-13 14:00 > 2026-07-13 22:00
yesterday's evening shift                                                      | 2026-07-13 14:00 > 2026-07-13 22:00
drum level by shift for yesterday                                              | 2026-07-13 00:00 > 2026-07-14 00:00
Which entries were recorded late in the last 24 hours?                         | 2026-07-13 09:30 > 2026-07-14 09:30
In the last 24 hours, which entries were recorded more than 30 minutes late?   | 2026-07-13 09:30 > 2026-07-14 09:30
Which entries were recorded late yesterday?                                    | 2026-07-13 00:00 > 2026-07-14 00:00
yesterday and today                                                            | 2026-07-13 00:00 > 2026-07-15 00:00
from yesterday 22:00 to now                                                    | 2026-07-13 22:00 > 2026-07-14 09:30
Monday 13 July 2026                                                            | 2026-07-13 00:00 > 2026-07-14 00:00
from Monday 13 July 08:00 to 10:00                                             | 2026-07-13 08:00 > 2026-07-13 10:00
from 10 pm yesterday to 6 am today                                             | 2026-07-13 22:00 > 2026-07-14 06:00
2026-07-13T08:00:00+05:30 to 2026-07-13T10:00:00+05:30                         | 2026-07-13 08:00 > 2026-07-13 10:00
2026-07-13 08:00 to 2026-07-13 10:00                                           | 2026-07-13 08:00 > 2026-07-13 10:00
from noon to 14:00 yesterday                                                   | 2026-07-13 12:00 > 2026-07-13 14:00
during the 13 July 2026 night shift                                            | 2026-07-13 22:00 > 2026-07-14 06:00
the past 2 weeks                                                               | 2026-06-30 09:30 > 2026-07-14 09:30
It may drift. Show yesterday.                                                  | 2026-07-13 00:00 > 2026-07-14 00:00
yesterday before correction                                                    | 2026-07-13 00:00 > 2026-07-14 00:00
from 08:00 to 10:00 on 12 July 2026 for the south line                         | 2026-07-12 08:00 > 2026-07-12 10:00
12 July 2026 from 08:00 to 10:00                                               | 2026-07-12 08:00 > 2026-07-12 10:00
1 July to 5 July                                                               | 2026-07-01 00:00 > 2026-07-06 00:00
from 08:00 until 10:00 yesterday                                               | 2026-07-13 08:00 > 2026-07-13 10:00
since 10 July 2026 08:00                                                       | 2026-07-10 08:00 > 2026-07-14 09:30
the shift log for yesterday                                                    | 2026-07-13 00:00 > 2026-07-14 00:00
yesterday in UTC                                                               | 2026-07-13 05:30 > 2026-07-14 05:30
"""
NEW_YEAR = """
on 30 December                                                                 | 2026-12-30 00:00 > 2026-12-31 00:00
from 30 December 22:00 to 2 January 06:00                                      | 2026-12-30 22:00 > 2027-01-02 06:00
from 30 December 22:00 to 2 January 2027 06:00                                 | 2026-12-30 22:00 > 2027-01-02 06:00
from 30 December 2026 22:00 to 2 January 06:00                                 | 2026-12-30 22:00 > 2027-01-02 06:00
last month                                                                     | 2026-12-01 00:00 > 2027-01-01 00:00
last week                                                                      | 2026-12-21 00:00 > 2026-12-28 00:00
from 30 December to 2 January                                                  | 2026-12-30 00:00 > 2027-01-03 00:00
"""
OPEN = """
from 22:00 to 06:00 on 12 July 2026
on 31 June 2026
on 29 February
until yesterday
from 2 to 4 pm yesterday
after 14:00 yesterday
at 14:00 yesterday
around 14:00 yesterday
yesterday afternoon
yesterday morning
yesterday night
between 06:00 and 08:00 this morning
between 06:00 and 08:00
from 02:00 to 04:00 IST on 12 July 2026
Monday's night shift
the night shift on Friday
the night shift 3 days ago
every night shift this week
the day shift over the last 7 days
last 2 months
last few hours
last day
on Monday
since 11:00
the day shift
last month's night shift
the graveyard shift
What steam pressure was recorded late last night?
the first half of yesterday
the first two hours of yesterday's night shift
the end of last week
yesterday and also today
from 06:00 until now
Tuesday 13 July 2026
20 July
tomorrow
in March
in 2025
13/07/2026
last 99999999999 days
12 July 0000
31 December 9999
at 25:00 yesterday
from 08:00 to 10:00 yesterday and 12:00 to 14:00 today
not yesterday
except yesterday
from midnight to 06:00 yesterday
week 28
over the last hour of yesterday
before 06:00 today
from 13 July
in the last 0 hours
from last Monday to Friday
yesterday from 22:00 to 06:00
how it looked half an hour ago
overnight
the hours run counter
last night's shift in UTC
yesterday from 08:00 to 10:00 UTC, not plant time
"""


@pytest.mark.parametrize(("phrase", "expected"), table(SETTLED))
def test_a_phrase_that_settles_its_window(phrase, expected):
    found = window(phrase, plant())
    assert found.known and (found.start, found.end) == tuple(map(moment, expected.split(" > "))), found


@pytest.mark.parametrize(("phrase", "expected"), table(NEW_YEAR))
def test_a_window_across_the_new_year(phrase, expected):
    found = window(phrase, plant("2027-01-02 09:30"))
    assert found.known and (found.start, found.end) == tuple(map(moment, expected.split(" > "))), found


@pytest.mark.parametrize("phrase", OPEN.strip().splitlines())
def test_a_phrase_that_leaves_something_open_becomes_a_question(phrase):
    found = window(phrase, plant())
    assert found is not None and not found.known and found.problem


@pytest.mark.parametrize("phrase", ['What is the drum level right now?', 'Which rounds were missed?', 'Raw drum level, hour by hour'])
def test_no_time_words_means_no_window(phrase):
    assert window(phrase, plant()) is None


def test_the_last_night_shift_is_the_last_one_that_ended():
    assert window("last night's shift", plant("2026-07-14 23:00")).start == moment("2026-07-13 22:00")
    assert not window("last night's shift", plant("2026-07-14 03:00")).known        # it is still running
    assert window("this night shift", plant("2026-07-14 03:00")).start == moment("2026-07-13 22:00")


@pytest.mark.parametrize(("phrase", "changes", "known"), [
    ("yesterday", {"clock": None}, False), ("yesterday", {"zone": None}, False), ("on 12 July", {"clock": None}, False),
    ("last 24 hours", {"zone": None}, True), ("on 12 July 2026", {"clock": None}, True), ("the last shift", {"shifts": {"night": SHIFTS["night"]}}, False),
])
def test_what_the_record_has_to_say_first(phrase, changes, known):
    assert window(phrase, plant(**changes)).known is known


def test_two_different_clocks_are_reported_as_the_reason():
    two_clocks = plant(clock=None, problem="The clock on the record is not one valid time.")
    assert window("yesterday", two_clocks).problem == two_clocks.problem


def test_an_open_end_accepts_any_end_after_the_clock():
    today = window("today", plant())
    assert today.accepts(moment("2026-07-14 00:00"), moment("2026-07-14 09:30")) and today.accepts(moment("2026-07-14 00:00"), moment("2026-07-15 00:00"))
    assert not today.accepts(moment("2026-07-14 00:00"), moment("2026-07-14 08:00")) and not today.accepts(moment("2026-07-13 00:00"), moment("2026-07-15 00:00"))


@pytest.mark.parametrize(("phrase", "late"), [
    ("more than four hours after the reading", 240), ("30 minutes late", 30), ("at least two hours late", 120), ("late by 45 minutes", 45), ("half an hour late", 30),
    ("an hour late", 60), ("late", None), ("in the last 24 hours", None),
])
def test_how_late_is_not_a_window(phrase, late):
    assert lateness(phrase) == late


def test_no_place_on_earth_is_25_hours_ahead():
    assert fixed_offset("+05:30").utcoffset(None) == timedelta(hours=5, minutes=30)
    with pytest.raises(ValueError):
        fixed_offset("+25:00")
