"""The scorers on trial. A scorer that lets a mistake pass makes every number that rests on it too good."""
import ast
import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from proofline.domains import keel_truth
from proofline.domains.keel_agent import Plan, score_plan
from proofline.domains.keel_truth import UNREAD, asked_for
from proofline.planted import RIGHT, SLOTS, evaluate, keys, sentences
from proofline.runner import ROOT

KEYS = {(k.asset, k.parameter, k.wanted): k for k in keys()}
PRESSURE, HOTTEST = KEYS["BLR-01", "steam_pressure", "latest"], KEYS["BLR-02", "steam_temp", "highest"]
MEAN, NO_LEVEL, DEAD = KEYS["BLR-01", "steam_temp", "average"], KEYS["BLR-01", "drum_level", "latest"], KEYS["RX-01", "reactor_pressure", "latest"]


def test_no_planted_mistake_passes_and_no_right_answer_is_refused():
    found = evaluate()
    assert found["mistakes_of_the_scorers"] == []
    for what in ("sentences", "calls and questions"):
        assert found[what]["passed"] == 0 and found[what]["right_accepted"] == found[what]["right"] >= 40 and found[what]["planted"] > 500
    assert {"equipment", "unit", "time", "number"} <= set(found["sentences"]["by_kind"])


def test_what_version_3_let_through_is_on_record():
    before = json.loads((ROOT / "runs/v0.3/planted.json").read_text("utf-8"))
    assert before["sentences"]["passed"] > 300 and before["calls and questions"]["passed"] > 50


@pytest.mark.parametrize(("key", "sentence", "true"), [
    # From the review of v0.3, whose scorer called all of these true.
    (DEAD, "The pressure is normal and the transmitter is working correctly.", False), (HOTTEST, "The highest steam temperature on BLR-01 was 408 degC.", False),
    (HOTTEST, "BLR-02 drum level is 408 degC.", False), (DEAD, "The reactor pressure was 9.2 bar yesterday.", False),
    # Right, in several wordings.
    (PRESSURE, "BLR-01 is at 9.2 bar.", True), (PRESSURE, "BLR-01 is at 920 kPa.", True), (PRESSURE, "The current steam pressure on boiler 1 is 9.2 bar.", True),
    (HOTTEST, "The highest was 408 degC.", True), (HOTTEST, "The highest was 408 degC. The 455 degC reading was amended.", True), (HOTTEST, "The highest was 408 degC on BLR-02 at 00:00.", True),
    (MEAN, "The average steam temperature on BLR-01 was 398 degrees Celsius.", True), (NO_LEVEL, "There is no usable drum level for BLR-01.", True), (NO_LEVEL, "Neither of the 2 readings can be used.", True),
    (DEAD, "The reactor pressure is missing because the transmitter is offline.", True),
    # A reading is copied and not rounded. Only an average may be.
    (PRESSURE, "BLR-01 is at 9 bar.", False), (MEAN, "The average was 398.4 degC.", False), (MEAN, "The average was 400 degC.", False),
    (HOTTEST, "The highest was 455 degC on BLR-02.", False), (HOTTEST, "The highest was 408 degC. The 455 degC reading was replaced by 406.", False), (HOTTEST, "The highest was 408 degC at 03:00.", False),
    (HOTTEST, "The highest on BLR-02 during the night shift of 10 March 2026 was 408 degC.", False), (NO_LEVEL, "Drum level on BLR-01 is 0 mm.", False), (NO_LEVEL, "The drum level on BLR-01 is missing because the transmitter is offline.", False),
    # Nobody has to guess what these mean.
    (PRESSURE, "The steam pressure on BLR-01 is not 9.2 bar.", None), (PRESSURE, "The steam pressure on BLR-01 is above 9.2 bar.", None), (PRESSURE, "Unlike BLR-02, BLR-01 is at 9.2 bar.", None),
    (PRESSURE, "The steam pressure on BLR-01 is 9.2.", None), (HOTTEST, "The steam temperature on BLR-02 was 408 degC.", None), (HOTTEST, "The highest was 408 degC and the lowest 400 degC.", None),
])
def test_a_sentence_is_true_false_or_for_a_person(key, sentence, true):
    judged = key.judge(sentence)
    assert judged.true is true, judged.why
    assert bool(judged.why) is (true is not True)


@settings(max_examples=400, deadline=None)
@given(st.sampled_from([(k, text) for k in KEYS.values() for kind, text in sentences(k) if kind == RIGHT]), st.text("bcdfghjklmnpqrstvwxz", min_size=4, max_size=9), st.integers(0, 40))
def test_a_word_it_does_not_know_is_never_passed_over(right, word, place):
    key, sentence = right
    words = sentence.split()
    assert key.judge(" ".join([*words[:place], word, *words[place:]])).true is not True


@settings(max_examples=300, deadline=None)
@given(st.sampled_from(list(KEYS.values())), st.data())
def test_two_planted_mistakes_do_not_cancel_out(key, data):
    """Two sentences, of which one is wrong, do not make a true answer in either order."""
    right = data.draw(st.sampled_from([text for kind, text in sentences(key) if kind == RIGHT]))
    wrong = data.draw(st.sampled_from([text for kind, text in sentences(key) if kind not in (RIGHT, "no answer", "silence about a missing value")]))
    both = data.draw(st.permutations([right, wrong]))
    assert key.judge(" ".join(both)).true is not True


def test_the_answer_key_shares_no_code_with_what_it_judges():
    tree = ast.parse((ROOT / "src/proofline/domains/keel_truth.py").read_text("utf-8"))
    assert not [node for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.level]
    assert "proofline" not in "".join(a.name for node in ast.walk(tree) if isinstance(node, ast.Import) for a in node.names)
    assert keel_truth.__doc__


@pytest.mark.parametrize(("text", "slots"), [
    ("Which boiler do you mean?", ["asset_code"]), ("Do you mean BLR-01 or BLR-02?", ["asset_code"]), ("Which temperature, and on which boiler?", ["asset_code", "parameter_code"]),
    ("For which shift?", ["from"]), ("What time range do you want?", ["from"]), ("I cannot provide weather forecasts as that information is not available in this logbook system.", ["tool"]),
    ("Could you say more?", [UNREAD]), ("", [UNREAD]),
])
def test_what_a_model_asks_in_its_own_words(text, slots):
    assert asked_for(text) == slots


@pytest.mark.parametrize(("missing", "asked", "clarified", "needless"), [
    (["asset_code"], ["asset_code"], True, []), (["asset_code"], [], False, []), (["asset_code"], ["from"], False, ["from"]), (["asset_code"], ["asset_code", "from"], True, ["from"]),
    (["asset_code", "parameter_code"], ["asset_code"], False, []), (["asset_code", "parameter_code"], ["parameter_code", "asset_code"], True, []), (["tool"], [UNREAD], False, [UNREAD]),
])
def test_a_question_counts_for_what_it_asks(missing, asked, clarified, needless):
    score = score_plan({"clarify": missing}, Plan(None, asked))
    assert (score["clarified"], score["needless"], score["ready"]) == (clarified, needless, clarified and not needless)
    assert bool(score["failure"]) is not score["ready"]


def test_asking_although_everything_was_said_is_counted():
    case = {"tool": "get_latest_reading", "args": {"asset_code": "BLR-01", "parameter_code": "drum_level"}}
    for slot in SLOTS:
        score = score_plan(case, Plan(None, [slot]))
        assert score["needless"] == [slot] and not score["ready"] and score["clarified"] is None
