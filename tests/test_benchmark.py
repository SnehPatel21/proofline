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
