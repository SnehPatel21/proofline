from datetime import datetime, time, timedelta, timezone

import pytest

from proofline.domains.keel import Site, wanted_tool
from proofline.domains.keel_time import Plant, window
from proofline.engine import verify
from proofline.model import CONTRADICTED, INSUFFICIENT, SUPPORTED

IST = timezone(timedelta(hours=5, minutes=30))
PLANT = Plant(datetime(2026, 7, 14, 9, 30, tzinfo=IST), IST, {"night": (time(22), time(6)), "day": (time(6), time(14))})


def at(day, hour, minute=0):
    return datetime(2026, 7, day, hour, minute, tzinfo=IST)


@pytest.mark.parametrize(("question", "start", "end"), [
    ("pressure during last night's shift", at(13, 22), at(14, 6)),
    ("yesterday's night shift", at(13, 22), at(14, 6)),              # the shift that starts yesterday
    ("level yesterday", at(13, 0), at(14, 0)),
    ("last 6 hours", at(14, 3, 30), at(14, 9, 30)),
    ("from 06:00 to 08:00 on 12 July 2026", at(12, 6), at(12, 8)),
    ("the day shift today", at(14, 6), at(14, 14)),
])
def test_windows(question, start, end):
    got = window(question, PLANT)
    assert (got.start, got.end) == (start, end)


def test_unknown_shift_is_a_problem_not_a_guess():
    got = window("the evening shift yesterday", PLANT)
    assert not got.known and "evening" in got.problem


def test_night_shift_asked_about_while_it_is_running_means_the_last_finished_one():
    running = Plant(datetime(2026, 7, 14, 23, 0, tzinfo=IST), IST, PLANT.shifts)
    assert window("last night's shift", running).start == at(13, 22)


CONTEXT = "Clock: 2026-07-14T09:30:00+05:30. The night shift runs 22:00 to 06:00 plant time. Drum level maps to drum_level. Steam pressure maps to steam_pressure."


def call(question, **changes):
    args = {"asset_code": "BLR-04", "parameter_code": "drum_level", "from": at(13, 22).isoformat(), "to": at(14, 6).isoformat(),
            "granularity": "raw"} | changes
    args = {k: v for k, v in args.items() if v is not None}
    return verify({"domain": "keel", "evidence": {"e1": question, "e2": CONTEXT}, "citations": ["e1", "e2"],
                   "proposal": {"tool": "get_parameter_trend", "args": args}})


QUESTION = "Raw drum level on BLR-04 during last night's shift."


def test_changing_one_thing_changes_only_that_slot():
    """Metamorphic check: the same call against a question with one word swapped."""
    assert call(QUESTION).verdict == SUPPORTED
    for old, new, slot in [("BLR-04", "BLR-05", "asset_code"), ("drum level", "steam pressure", "parameter_code"),
                           ("last night's shift", "yesterday", "from"), ("Raw", "Hourly", "granularity")]:
        decision = call(QUESTION.replace(old, new))
        wrong = {c.text.split(" = ")[0] for c in decision.claims if c.verdict != SUPPORTED}
        assert decision.verdict == CONTRADICTED and wrong == {slot}, (new, wrong)


def test_no_asset_means_ask():
    decision = call(QUESTION.replace(" on BLR-04", ""))
    assert decision.verdict == INSUFFICIENT and decision.question == "Which asset do you mean?"


def test_missing_argument_is_not_approved():
    assert call(QUESTION, granularity=None).verdict != SUPPORTED


@pytest.mark.parametrize(("question", "tool"), [
    ("What is it right now?", "get_latest_reading"), ("Plot it by shift", "get_parameter_trend"),
    ("Which overrides are past expiry?", "list_expired_overrides"), ("Tell me about the boiler", None),
])
def test_intent_is_only_claimed_when_the_words_are_there(question, tool):
    assert wanted_tool(question) == tool


def test_disputed_alias_keeps_both_candidates():
    site = Site.from_text({"e1": "The big boiler is BLR-04.", "e2": "The big boiler is BLR-07."})
    assert site.aliases["big boiler"] == {"BLR-04", "BLR-07"}


@pytest.mark.parametrize(("sentence", "result", "verdict"), [
    ("Drum level on BLR-04 was 0 mm.", "Tool result: BLR-04 drum_level, value null, status NO_DATA.", CONTRADICTED),
    ("Steam pressure on BLR-04 was 910 kPa.", "Tool result: BLR-04 steam_pressure 9.1 bar.", SUPPORTED),
    ("Steam pressure on BLR-04 was 9.1 psi.", "Tool result: BLR-04 steam_pressure 9.1 bar.", CONTRADICTED),
])
def test_a_right_call_can_still_get_a_false_summary(sentence, result, verdict):
    assert verify({"domain": "keel", "evidence": {"e1": result}, "citations": ["e1"], "proposal": sentence}).verdict == verdict
