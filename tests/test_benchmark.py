"""The benchmark files are what they claim to be, and answers stay out of the inference path."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from proofline import runner
from proofline.engine import verify
from proofline.model import SUPPORTED
from proofline.runner import ROOT, load_answers, paths, read_jsonl

SPLITS = ("development", "validation", "test")
ALL = [split for split in runner.SPLITS if paths(split)[0].exists()]
ORDINARY_WORDS = "production-grade"   # one family is named after a phrase the superlative check has to know


def test_compiled_files_match_their_source():
    done = subprocess.run([sys.executable, str(ROOT / "benchmark/build.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


def test_no_case_id_is_used_twice():
    """The site and the review sheets look cases up by ID alone."""
    ids = [c["id"] for split in ALL for c in read_jsonl(paths(split)[0])]
    assert len(set(ids)) == len(ids)


def test_sizes_and_no_family_in_two_splits():
    families = {s: {a["family"] for a in load_answers(s)} for s in SPLITS}
    assert [len(families[s]) for s in SPLITS] == [72, 24, 24]
    assert not (families["development"] & families["test"] or families["validation"] & families["test"]
                or families["development"] & families["validation"])


def test_cases_carry_no_label_family_or_reason():
    for split in SPLITS:
        for case in read_jsonl(paths(split)[0]):
            assert set(case) == {"id", "domain", "evidence", "proposal", "citations"}
            assert re.fullmatch(r"c-[0-9a-f]{10}", case["id"])


def test_package_never_mentions_a_case():
    """No case ID, family name or full proposal may appear in the code or the prompts."""
    source = "\n".join(p.read_text("utf-8") for p in (ROOT / "src").rglob("*") if p.suffix in (".py", ".txt"))
    for split in ("probe", "probe2", "stress", "brief", "long"):
        assert not [c["id"] for c in read_jsonl(paths(split)[0]) if c["id"] in source or isinstance(c["proposal"], str) and c["proposal"] in source]
    for split in ("starter", *SPLITS):
        for case, answer in zip(sorted(read_jsonl(paths(split)[0]), key=lambda c: c["id"]),
                                sorted(load_answers(split), key=lambda a: a["id"]), strict=True):
            family = answer["family"].split("/")[1]
            assert case["id"] not in source and (split == "starter" or family == ORDINARY_WORDS or family not in source)
            assert not isinstance(case["proposal"], str) or case["proposal"] not in source


def test_original_starter_scorer_still_runs():
    done = subprocess.run([sys.executable, str(ROOT / "starter/challenge.py")], capture_output=True, text=True)
    assert "Correct verdicts: 10/24" in done.stdout


@pytest.mark.parametrize("split", ["starter", "development", "validation"])
def test_rules_alone_do_not_regress(split):
    """A release gate for the checks. The numbers are the last accepted ones, not targets, and no model takes part."""
    from proofline.runner import run
    result = run("C-rules-only", split, progress=False)["score"]
    floor = {"starter": (24, 0), "development": (137, 2), "validation": (47, 1)}[split]
    assert result["correct"]["count"] >= floor[0] and result["false_approvals"]["count"] <= floor[1], json.dumps(result["correct"])


def test_no_check_refutes_a_true_line_from_another_trade():
    """A firm finding cannot be overruled, so one that hits a true line is the costliest mistake a check can make. An earlier
    version, written around software projects, refused 27 of these lines from nursing, catering, driving and farming."""
    truth = {a["id"]: a["verdict"] for a in load_answers("stress")}
    refuted, caught = [], 0
    for case in read_jsonl(paths("stress")[0]):
        firm = [c for c in verify(case).claims if c.firm and c.verdict != SUPPORTED and c.reason_code != "NO_OBJECTION"]
        if truth[case["id"]] == SUPPORTED:
            refuted += [(case["proposal"], c.explanation) for c in firm]
        else:
            caught += bool(firm)
    assert not refuted and caught >= 10      # the other false lines are the model's to find


def test_answers_are_read_only_after_predictions():
    text = Path(ROOT / "src/proofline/engine.py").read_text("utf-8") + Path(ROOT / "src/proofline/approaches.py").read_text("utf-8")
    assert "answers" not in text


# --- sentences that language models wrote and people marked ---------------------------------------------------------------

@pytest.fixture
def ragtruth(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "benchmark"))
    import ragtruth
    return ragtruth


def test_the_marks_of_the_annotators_become_labels(ragtruth):
    conflict, baseless = {"label_type": "Evident Conflict"}, {"label_type": "Subtle Baseless Info"}
    assert [ragtruth.label(marks) for marks in ([], [conflict], [baseless], [baseless, conflict])] == ["supported", "contradicted", "insufficient", "contradicted"]
    assert ragtruth.label([baseless | {"implicit_true": True}]) is None and ragtruth.label([baseless, conflict | {"due_to_null": True}]) is None


@pytest.mark.parametrize(("sentence", "fit"), [
    ("The restaurant opens at nine on weekdays and offers a terrace.", True), ("It opens at nine on weekdays and offers a terrace.", False), ("Overall, they serve a wide range of dishes there.", False),
    ("The passage says that the restaurant opens at nine.", False), ("It opens at nine.", False), ("The restaurant opens at nine on weekdays and", False),
])
def test_a_drawn_sentence_stands_for_itself(ragtruth, sentence, fit):
    assert ragtruth.stands_alone(sentence) == fit


def test_data_becomes_lines_that_a_person_can_read(ragtruth):
    assert ragtruth.lines({"name": "Mika", "hours": None, "attributes": {"WiFi": False}, "review": [{"stars": 5.0}]}) == ["name: Mika", "hours: not stated", "attributes, WiFi: no", "review 1, stars: 5.0"]


def test_the_name_of_a_drawn_case_does_not_give_its_label_away():
    """At first a case was named by the hash that had chosen it. The first of many hashes is a small one, so every clean sentence began with 000."""
    for split in runner.KEPT_ELSEWHERE:
        if paths(split)[1].exists():
            answers = load_answers(split)
            by_name = [a["verdict"] == SUPPORTED for a in sorted(answers, key=lambda a: a["id"])]
            half = len(by_name) // 2
            assert len(answers) in (48, 139) and abs(sum(by_name[:half]) - sum(by_name[half:])) < half / 2


def test_a_published_run_holds_no_word_of_a_text_that_belongs_to_others():
    from fakes import agrees, models, reader
    from proofline.approaches import make
    secret = {"domain": "general", "evidence": {"e1": "Zanzibar ferries leave at noon.\nThe quay is closed on Sundays."}, "proposal": "Zanzibar ferries leave at noon on Mondays.", "citations": ["e1"]}
    for answer in (agrees, lambda *_: "Zanzibar without a score", lambda *_: "Relevant_sentences: Zanzibar\nRationale: Zanzibar ferries.\nClaim_error_span: noon on Mondays\nSince there is\n<score> yes </score>"):
        row = runner.timed(make("C", models(grounding=reader(answer) if answer is agrees else answer), 1), secret)
        bare = runner.without_words(row)
        assert "Zanzibar" in json.dumps(row) and not re.search("Zanzibar|noon|quay|Monday", json.dumps(bare), re.I)
        assert (bare["verdict"], bare["latency_ms"], len(bare["claims"]), bool(bare.get("error"))) == (row["verdict"], row["latency_ms"], len(row["claims"]), bool(row.get("error")))
