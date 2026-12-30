"""The benchmark files are what they claim to be, and answers stay out of the inference path."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from proofline.runner import ROOT, load_answers, paths, read_jsonl

SPLITS = ("development", "validation", "test")
ORDINARY_WORDS = "production-grade"   # one family is named after a phrase the superlative check has to know


def test_compiled_files_match_their_source():
    done = subprocess.run([sys.executable, str(ROOT / "benchmark/build.py"), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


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
    for split in ("starter", *SPLITS):
        for case, answer in zip(sorted(read_jsonl(paths(split)[0]), key=lambda c: c["id"]),
                                sorted(load_answers(split), key=lambda a: a["id"]), strict=True):
            family = answer["family"].split("/")[1]
            assert case["id"] not in source and (split == "starter" or family == ORDINARY_WORDS or family not in source)
            assert not isinstance(case["proposal"], str) or case["proposal"] not in source


def test_locked_split_refuses_without_the_flag(capsys):
    from proofline.cli import main
    assert main(["run", "--split", "test", "--approach", "A"]) == 2
    assert "locked" in capsys.readouterr().err


def test_original_starter_scorer_still_runs():
    done = subprocess.run([sys.executable, str(ROOT / "starter/challenge.py")], capture_output=True, text=True)
    assert "Correct verdicts: 10/24" in done.stdout


@pytest.mark.parametrize("split", ["starter", "development", "validation"])
def test_rules_alone_do_not_regress(split):
    """A release gate. The numbers are the last accepted ones, not targets."""
    from proofline.runner import run
    result = run("C-no-judge", split, progress=False)["score"]
    floor = {"starter": (23, 0), "development": (136, 1), "validation": (46, 0)}[split]
    assert result["correct"]["count"] >= floor[0] and result["false_approvals"]["count"] <= floor[1], json.dumps(result["correct"])


def test_answers_are_read_only_after_predictions():
    text = Path(ROOT / "src/proofline/engine.py").read_text("utf-8") + Path(ROOT / "src/proofline/approaches.py").read_text("utf-8")
    assert "answers" not in text
