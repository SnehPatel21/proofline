"""Is this the call the operator asked for, and does the sentence say what the tool returned?"""
from datetime import datetime, timedelta, timezone

import pytest

from proofline.domains.keel import Site, wanted_parameters, wanted_tool
from proofline.engine import Options, verify
from proofline.model import CONTRADICTED, INSUFFICIENT, SUPPORTED

IST = timezone(timedelta(hours=5, minutes=30))


def at(day, hour, minute=0):
    return datetime(2026, 7, day, hour, minute, tzinfo=IST)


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


def test_a_parameter_the_words_cannot_mean_is_refuted_even_when_two_others_fit():
    context = CONTEXT + " Codes on file: feed_flow, steam_flow, drum_level."
    decision = verify({"domain": "keel", "evidence": {"e1": "Raw flow on BLR-04 yesterday.", "e2": context}, "citations": ["e1", "e2"], "proposal": {
        "tool": "get_parameter_trend", "args": {"asset_code": "BLR-04", "parameter_code": "drum_level", "from": at(13, 0).isoformat(), "to": at(14, 0).isoformat(), "granularity": "raw"}}})
    assert "WRONG_PARAMETER" in {c.reason_code for c in decision.claims}


def test_no_asset_means_ask():
    decision = call(QUESTION.replace(" on BLR-04", ""))
    assert decision.verdict == INSUFFICIENT and decision.question == "Which asset do you mean?"


def test_missing_argument_is_not_approved():
    assert call(QUESTION, granularity=None).verdict != SUPPORTED


SITE = Site.from_text({"e1": CONTEXT + " Flue gas oxygen, also called stack O2, maps to flue_gas_o2. Drum maps to drum_level. The big boiler is BLR-04."})


@pytest.mark.parametrize(("question", "tool"), [
    ("What is the drum level right now?", "get_latest_reading"), ("Plot steam pressure by shift", "get_parameter_trend"),
    ("Which overrides are past expiry?", "list_expired_overrides"), ("Who keyed readings in late on Monday?", "list_late_entries"),
    ("Standard deviation of steam pressure yesterday", "get_parameter_trend"), ("Open deviations this week", "list_open_deviations"),
    # nothing says which measurement, so a person or a model has to decide
    ("What is it right now?", None), ("Plot it by shift", None), ("Tell me about the big boiler", None), ("What is open right now?", None),
])
def test_intent_is_only_claimed_when_the_words_are_there(question, tool):
    assert wanted_tool(question, SITE) == tool


@pytest.mark.parametrize(("question", "codes"), [
    ("Drum level on BLR-04?", {"drum_level"}), ("How high is the drum?", {"drum_level"}), ("Oxygen in the stack gas on BLR-04?", {"flue_gas_o2"}),
    ("What is the current steam pressure?", {"steam_pressure"}), ("Anything new?", set()),
    ("Drum pressure on BLR-04?", {"drum_level", "steam_pressure"}),     # "drum" is a synonym of the level, and nobody asked for a level
])
def test_a_measurement_is_only_settled_by_its_whole_name(question, codes):
    assert wanted_parameters(question, SITE)[0] == codes


def test_the_only_boiler_with_a_level_sensor_is_not_the_only_boiler():
    site = {"e2": "BLR-04 is the only boiler with a drum level sensor. " + CONTEXT}
    ask = {"domain": "keel", "citations": ["e1", "e2"], "proposal": {"tool": "get_latest_reading", "args": {"asset_code": "BLR-04", "parameter_code": "steam_pressure"}}}
    assert verify(ask | {"evidence": {"e1": "What is the steam pressure right now?"} | site}).verdict == INSUFFICIENT
    ask["proposal"]["args"]["parameter_code"] = "drum_level"
    assert verify(ask | {"evidence": {"e1": "What is the drum level right now?"} | site}).verdict == SUPPORTED


@pytest.mark.parametrize(("question", "tool", "args", "code"), [
    ("Which entries on BLR-04 yesterday have not been approved?", "list_entries", {"from": at(13, 0).isoformat(), "to": at(14, 0).isoformat(), "asset_code": "BLR-04", "status": "APPROVED"}, "WRONG_FILTER"),
    ("Which bypasses were active on BLR-04 in the past 24 hours?", "list_active_overrides", {"asset_code": "BLR-04"}, "WINDOW_DROPPED"),
    ("Which bypasses are active on BLR-04?", "list_active_overrides", {}, "ASSET_DROPPED"),
    ("Which entries yesterday were recorded over 30 minutes late?", "list_late_entries", {"from": at(13, 0).isoformat(), "to": at(14, 0).isoformat()}, "FILTER_DROPPED"),
])
def test_what_a_call_leaves_out_or_turns_round(question, tool, args, code):
    decision = verify({"domain": "keel", "evidence": {"e1": question, "e2": CONTEXT}, "citations": ["e1", "e2"], "proposal": {"tool": tool, "args": args}})
    assert decision.verdict != SUPPORTED and code in {c.reason_code for c in decision.claims}


def test_disputed_alias_keeps_both_candidates():
    site = Site.from_text({"e1": "The big boiler is BLR-04.", "e2": "The big boiler is BLR-07."})
    assert site.aliases["big boiler"] == {"BLR-04", "BLR-07"}


def test_a_plain_alias_needs_no_article():
    assert Site.from_text({"e1": "Dryer 3 is DRY-03."}).aliases["dryer 3"] == {"DRY-03"}


SERIES = "Tool result: BLR-04 steam_temp, night shift: 438, 441, 467, 440 degC. The 467 reading was later marked AMENDED and replaced by 439."


@pytest.mark.parametrize(("sentence", "code"), [
    ("Leaving out the amended reading, steam temperature on BLR-04 peaked at 441 degC.", None),
    ("Leaving out the amended reading, steam temperature on BLR-05 peaked at 441 degC.", "WRONG_ASSET"),
    ("Leaving out the amended reading, steam temperature on BLR-04 peaked at 441 degF.", "UNIT_CHANGED"),
    ("Steam temperature on BLR-04 peaked at 467 degC.", "USES_SUPERSEDED_VALUE"),
    ("Steam temperature on BLR-04 stayed below 442 degC because the pump was replaced.", "CAUSE_NOT_ESTABLISHED"),
])
def test_a_right_number_can_sit_in_a_wrong_sentence(sentence, code):
    decision = verify({"domain": "keel", "evidence": {"e1": SERIES}, "citations": ["e1"], "proposal": sentence}, options=Options(silence_approves=True))
    assert {c.reason_code for c in decision.claims if c.verdict != SUPPORTED} == ({code} if code else set())


TWO = "Tool result: BLR-04 steam_pressure 9.1 bar. Tool result: BLR-05 steam_pressure 8.8 bar."
LIMITS = "Tool result: BLR-04 steam_pressure 9.1 bar, alert limit 9.5, action limit 10.5."


@pytest.mark.parametrize(("sentence", "result", "verdict"), [
    ("Drum level on BLR-04 was 0 mm.", "Tool result: BLR-04 drum_level, value null, status NO_DATA.", CONTRADICTED),
    ("Steam pressure on BLR-04 was 910 kPa.", "Tool result: BLR-04 steam_pressure 9.1 bar.", SUPPORTED),
    ("Steam pressure on BLR-04 was 9.1 psi.", "Tool result: BLR-04 steam_pressure 9.1 bar.", CONTRADICTED),
    ("The drum on BLR-04 was at 212 degC.", "Tool result: BLR-04 steam_pressure 9.1 bar.", INSUFFICIENT),
    # the value has to belong to the asset next to it
    ("BLR-04 was at 9.1 bar and BLR-05 was at 8.8 bar.", TWO, SUPPORTED), ("BLR-04 was at 8.8 bar and BLR-05 was at 9.1 bar.", TWO, CONTRADICTED),
    # every number counts, not only the first
    ("Steam temperature on BLR-04 averaged 440 degC and peaked at 999 degC.", SERIES, CONTRADICTED),
    ("Steam temperature on BLR-04 averaged 440 degC and peaked at 441 degC.", SERIES, SUPPORTED),
    # a flag on one boiler says nothing about another
    ("Drum level on BLR-04 was 52 mm.", "Tool result: BLR-04 drum_level 52 mm. Tool result: BLR-05 drum_level value null, status NO_DATA.", SUPPORTED),
    ("Drum level on BLR-05 was 52 mm.", "Tool result: BLR-04 drum_level 52 mm. Tool result: BLR-05 drum_level value null, status NO_DATA.", CONTRADICTED),
    # limits, both ways round
    ("Steam pressure on BLR-04 was 9.1 bar, not above the alert limit.", LIMITS, SUPPORTED), ("Steam pressure on BLR-04 was 9.1 bar, above the alert limit.", LIMITS, CONTRADICTED),
    ("Steam pressure on BLR-04 did not exceed the alert limit at 9.1 bar.", LIMITS, SUPPORTED),
    # rounding is fine, another number is not
    ("Steam pressure on BLR-04 averaged 2.4 bar.", "Tool result: BLR-04 steam_pressure: 2.1, 2.4, 2.6 bar.", SUPPORTED),
    ("Steam temperature on BLR-04 was 440 degC.", "Tool result: BLR-04 steam_temp 441 degC.", CONTRADICTED),
])
def test_a_right_call_can_still_get_a_false_summary(sentence, result, verdict):
    assert verify({"domain": "keel", "evidence": {"e1": result}, "citations": ["e1"], "proposal": sentence},
                  options=Options(silence_approves=True)).verdict == verdict


OBSERVED = "Tool result: BLR-01 steam_pressure 9.0 bar, observed 2026-07-14T06:00:00+05:30. Tool result: BLR-01 steam_pressure 9.2 bar, observed 2026-07-14T{}:00+05:30."


@pytest.mark.parametrize(("value", "seen", "rule", "verdict"), [
    ("9.2", "09:25", " Readings older than an hour are stale.", SUPPORTED), ("9.0", "09:25", " Readings older than an hour are stale.", CONTRADICTED),
    ("9.2", "07:00", " Readings older than an hour are stale.", CONTRADICTED), ("9.2", "07:00", " Readings older than twenty-four hours are stale.", SUPPORTED),
    ("9.2", "07:00", "", INSUFFICIENT),       # nobody said when a reading stops being current
])
def test_now_means_the_newest_reading_and_a_fresh_one(value, seen, rule, verdict):
    decision = verify({"domain": "keel", "evidence": {"e1": OBSERVED.format(seen), "e2": "Clock: 2026-07-14T09:30:00+05:30." + rule}, "citations": ["e1", "e2"],
                       "proposal": f"Steam pressure on BLR-01 is now {value} bar."}, options=Options(silence_approves=True))
    assert decision.verdict == verdict


PUMPS = "Pump 1 is PMP-01. Pump 2 is PMP-02. Discharge pressure maps to discharge_pressure. Motor current maps to motor_current."


@pytest.mark.parametrize(("question", "asset", "parameter", "code"), [
    ("What is the discharge pressure of the second pump right now?", "PMP-02", "discharge_pressure", "ASSET_AGREES"),
    ("What is the discharge pressure of pump two right now?", "PMP-02", "discharge_pressure", "ASSET_AGREES"),
    ("What is the discharge pressure of the second pump right now?", "PMP-01", "discharge_pressure", "WRONG_ASSET"),
    ("What is the discharge pressure of the third pump right now?", "PMP-01", "discharge_pressure", "ASSET_AMBIGUOUS"),      # the plant lists no third one
    ("What is the pressure on PMP-01 right now?", "PMP-01", "motor_current", "WRONG_PARAMETER"),
    ("What is the current discharge pressure on PMP-01?", "PMP-01", "discharge_pressure", "PARAMETER_AGREES"),               # here "current" only means "now"
])
def test_equipment_by_its_number_and_a_measurement_of_another_kind(question, asset, parameter, code):
    decision = verify({"domain": "keel", "evidence": {"e1": question, "e2": PUMPS}, "citations": ["e1", "e2"], "proposal": {"tool": "get_latest_reading", "args": {"asset_code": asset, "parameter_code": parameter}}})
    assert code in {c.reason_code for c in decision.claims}
    assert (decision.verdict == SUPPORTED) == code.endswith("_AGREES") and (decision.verdict == CONTRADICTED) == code.startswith("WRONG_")
