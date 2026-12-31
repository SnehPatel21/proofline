"""The steps between a question and a sentence. Expected values here were read off the fixture by hand."""

import pytest

from fakes import agrees, broken, models, reader, session
from proofline.domains.keel_agent import (
    MockPlant,
    Plan,
    PlantFacts,
    bind,
    describe,
    model_plan,
    score_plan,
    score_v1,
)
from proofline.domains.keel_truth import UNREAD, true_answer
from proofline.engine import verify
from proofline.keel_eval import evaluate, load
from proofline.model import SUPPORTED

V2 = load("tool-selection-v2.json")
MOCK = load("mock-plant.json")
FACTS = PlantFacts.load(V2["plant"])
NIGHT = {"from": "2026-03-09T22:00:00+05:30", "to": "2026-03-10T06:00:00+05:30"}


def trend(**changes):
    args = {"asset_code": "BLR-02", "parameter_code": "steam_temp", **NIGHT, "granularity": "raw"} | changes
    return {"tool": "get_parameter_trend", "args": {k: v for k, v in args.items() if v is not None}}


ASKED = "Highest steam temperature on boiler 2 during yesterday's night shift, excluding corrected readings."


def test_wrong_proposal_is_replaced_slot_by_slot():
    plan = bind(ASKED, FACTS, trend(asset_code="BLR-01", granularity="day", to="2026-03-09T23:59:00+05:30"))
    assert plan.call == trend()
    assert {(c["slot"], c["bound"]) for c in plan.changes} == {("asset_code", "BLR-02"), ("granularity", "raw"), ("to", NIGHT["to"])}


def test_same_instant_in_another_offset_is_not_a_change():
    plan = bind(ASKED, FACTS, trend(**{"from": "2026-03-09T16:30:00Z"}))
    assert plan.changes == []


@pytest.mark.parametrize(("question", "slot"), [
    ("Show the boiler steam temperature during yesterday's night shift.", "asset_code"),
    ("Steam temperature trend for BLR-02.", "from"),
    ("Raise the steam temperature on BLR-02 to 410.", "tool"),
])
def test_unsettled_requests_become_questions(question, slot):
    plan = bind(question, FACTS, trend())
    assert plan.call is None and slot in plan.ask and plan.why[slot]


def test_a_filter_nobody_asked_for_is_dropped_and_a_bucket_size_is_marked():
    """An extra filter hides rows in silence. A bucket size has to be something, so the model's choice stays and is marked."""
    plan = bind("Any breaches on BLR-01 yesterday?", FACTS, {"tool": "list_out_of_range", "args": {"asset_code": "BLR-01", "breach_level": "SPEC", "limit": 1}})
    assert set(plan.call["args"]) == {"asset_code", "from", "to"} and {c["slot"] for c in plan.changes if c["bound"] is None} == {"breach_level", "limit"}
    plan = bind("Steam temperature trend for BLR-01 yesterday.", FACTS, trend(asset_code="BLR-01", granularity="day"))
    assert plan.call["args"]["granularity"] == "day" and plan.unverified == ["granularity"]


@pytest.mark.parametrize(("question", "call"), [
    ("Lower drum level on BLR-01 right now?", True), ("Set point for steam pressure on BLR-01 right now?", True), ("Lower the drum level on BLR-01.", False),
    ("Could you lower the drum level on BLR-01?", False), ("Latest drum level on BLR-01, and email it to the shift lead.", False),
])
def test_a_request_to_change_something_goes_to_a_person(question, call):
    assert (bind(question, FACTS, None).call is not None) is call


def test_the_binder_and_the_checker_read_a_request_the_same_way():
    """Whatever the binder settles, the checker accepts. Every other call in the fixture it refuses."""
    calls = [c for c in V2["cases"] if "args" in c]
    for asked in V2["cases"]:
        for case in calls:
            decision = verify({"domain": "keel", "evidence": {"e1": asked["question"], "e2": FACTS.text}, "citations": ["e1", "e2"], "proposal": {"tool": case["tool"], "args": case["args"]}})
            same = "args" in asked and (asked["tool"], asked["args"]) == (case["tool"], case["args"])
            assert (decision.verdict == SUPPORTED) is same, (asked["question"], case["tool"], case["args"])


def test_binder_alone_solves_the_fixture_it_was_developed_on():
    plans = [score_plan(c, bind(c["question"], FACTS, None)) for c in V2["cases"]]
    assert [p["failure"] for p in plans if not p["ready"]] == []


def test_binder_alone_is_silent_rather_than_wrong_on_keel_v1():
    cases = load("tool-selection-v1.json")["cases"]
    plans = [bind(c["question"], FACTS, None) for c in cases]
    assert [c["question"] for c, p in zip(cases, plans, strict=True) if p.tool not in (None, c["expected_tool"])] == []


# --- scoring: one broken part must show up in one column ---

CASE = {"tool": "get_parameter_trend", "args": trend()["args"], "any_of": {}}


@pytest.mark.parametrize(("change", "column"), [
    ({"asset_code": "BLR-01"}, "asset"), ({"parameter_code": "steam_pressure"}, "parameter"),
    ({"to": "2026-03-10T07:00:00+05:30"}, "time"), ({"granularity": "day"}, "other"), ({"granularity": "weekly"}, "schema"),
])
def test_one_fault_one_column(change, column):
    assert score_plan(CASE, Plan(trend()))["ready"]
    got = score_plan(CASE, Plan(trend(**change)))
    assert not got["ready"] and got[column] is False
    others = {"tool", "asset", "parameter", "time"} - {column}
    assert all(got[o] for o in others)


def test_extra_argument_and_wrong_question_are_failures():
    assert score_plan({"tool": "get_latest_reading", "args": {"asset_code": "BLR-01", "parameter_code": "drum_level"}},
                      Plan({"tool": "get_latest_reading", "args": {"asset_code": "BLR-01", "parameter_code": "drum_level", "from": "x"}}))["ready"] is False
    ask = {"clarify": ["asset_code"]}
    assert score_plan(ask, Plan(None, ["asset_code"]))["ready"] and not score_plan(ask, Plan(trend()))["ready"]
    assert not score_plan(ask, Plan(None, error="model offline"))["ready"]


def test_v1_cases_without_expected_arguments_are_counted_not_credited():
    cases = [{"question": "a", "expected_tool": "get_parameter_trend", "expected_args_subset": {}},
             {"question": "b", "expected_tool": "get_parameter_trend", "expected_args_subset": {"asset_code": "BLR-02"}}]
    got = score_v1(cases, [Plan(trend(), tool="get_parameter_trend")] * 2)
    assert got["argument_subset"]["of"] == 1 and got["cases_without_expected_arguments"] == 1


# --- results and sentences ---

TRUTHS = [9.2, 8.7, None, 51, 397, 42.5, None, 408, 400, 109, 106, 398.125]


def test_truths_match_the_values_read_off_the_fixture():
    plant = MockPlant(MOCK["readings"])
    got = [true_answer(a["question"], plant.execute(a["call"])) for a in MOCK["answers"]]
    assert [None if g is None else pytest.approx(t, abs=0.01) for g, t in zip(got, TRUTHS, strict=True)] == got


def test_window_end_is_exclusive():
    rows = MockPlant(MOCK["readings"]).execute(trend(to="2026-03-10T05:00:00+05:30"))
    assert max(r["at"] for r in rows) == "2026-03-10T04:00:00+05:30"


def test_evidence_text_names_missing_and_replaced_readings():
    text = describe(MockPlant(MOCK["readings"]).execute(trend()))
    assert "455 reading was later marked AMENDED and replaced by 405.5" in text and "No value was recorded at 02:00" in text
    assert "NO_DATA" in describe([])


# --- the model in the loop, scripted ---

def test_model_plan_reads_calls_and_refusals():
    call, _ = model_plan(session(lambda *_: {"calls": [trend()], "text": ""}), ASKED, FACTS, 1)
    assert call.call == trend()
    asked, _ = model_plan(session(lambda *_: {"calls": [], "text": "Which boiler?"}), ASKED, FACTS, 1)
    assert asked.call is None and asked.ask == ["asset_code"] and asked.why["asset_code"] == "Which boiler?"
    unclear, _ = model_plan(session(lambda *_: {"calls": [], "text": "Hm."}), ASKED, FACTS, 1)
    assert unclear.ask == [UNREAD]


def test_several_calls_raise_what_they_differ_in():
    """Two calls for two boilers say that the boiler is open. That the measurement was open too, nobody has noticed."""
    several, _ = model_plan(session(lambda *_: {"calls": [trend(), trend(asset_code="BLR-01")], "text": ""}), ASKED, FACTS, 1)
    assert several.call is None and several.ask == ["asset_code"]
    assert score_plan({"clarify": ["asset_code"]}, several)["ready"] and not score_plan({"clarify": ["asset_code", "parameter_code"]}, several)["clarified"]


def test_offline_model_scores_zero_and_binding_does_not_hide_it():
    result = evaluate_scripted(broken)
    assert result["v2"]["model"]["ready"]["count"] == 0
    assert all(r["error"] for r in result["rows"]["model"])
    assert result["answer_summary"]["no_sentence"] == 12 and result["answer_summary"]["false_sentences"] == 0


def test_what_the_answer_key_cannot_read_is_named_and_not_guessed():
    def answer(system, user, schema):
        return "Perhaps around noon." if "TOOL RESULT" in user else {"calls": [], "text": "Hm."}
    result = evaluate_scripted(answer)
    assert len(result["unread"]) == len(V2["cases"]) + 12 and result["answer_summary"]["false_sentences"] == 0
    assert all(a["true"] is None and "Not read" in a["why"] for a in result["answers"])


def test_false_sentences_are_counted_against_the_checker():
    """A model that always names the amended spike."""
    def answer(system, user, schema):
        if "TOOL RESULT" in user:
            return "The value is 455 degC."
        return {"calls": [], "text": "?"}
    result = evaluate_scripted(answer)   # and a grounding model that approves whatever it is shown
    summary = result["answer_summary"]
    assert summary["false_sentences"] == summary["sentences"] == 12
    assert summary["false_caught"]["count"] == 12


def evaluate_scripted(answer):
    return evaluate(models(answer, reader(agrees)), trials=1, progress=False)
