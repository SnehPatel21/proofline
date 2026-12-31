"""README.md, DECISIONS.md and the front page also state results in words. Those sentences have to match the run files, like the tables."""
from proofline.model import SUPPORTED
from proofline.report import duel, run, trials
from proofline.runner import ROOT

NEW_TO_V2 = ("probe2", "vitaminc")


def words(name):
    return " ".join((ROOT / name).read_text("utf-8").split())


def count(version, split, approach, key):
    return run(version, split, approach)["score"][key]["count"]


def across_repeats(version, split, approach, key="correct"):
    found = [r["score"][key]["count"] for r in trials(version, split, approach)]
    return f"{min(found)} to {max(found)}"


def test_the_story_of_the_first_version():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    ours, prompt = across_repeats("v0.1", "probe", "C"), across_repeats("v0.1", "probe", "B")
    assert f"got {count('v0.1', 'test', 'C', 'correct')} of 48 verdicts right on its locked test" in readme
    assert f"it got {ours} right, and **one careful prompt to a small model beat it** with {prompt}." in readme
    assert f"v0.1 got {ours} right and approved {count('v0.1', 'probe', 'C', 'false_approvals')} of 41 false claims" in decisions
    assert f"got {prompt} right and approved {across_repeats('v0.1', 'probe', 'B', 'false_approvals')}." in decisions


def test_the_figures_of_the_second_version():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    let_through = {(v, s, a): count(v, s, a, "false_approvals") for v, s, a in (("v0.2", "probe2", "C"), ("v0.2", "vitaminc", "C"), ("v0.1", "probe2", "C"), ("v0.2", "probe2", "C-reader-only"))}
    whole, others, before, alone = let_through.values()
    assert f"Version 0.2 approved {whole} false claims where version 0.1 approved {before}" in readme
    assert f"there were {whole} false approvals with the checks and extra questions and {alone} without" in readme
    assert f"{whole} of 41 and {others} of 100 in the table above" in readme
    right = {(s, a): count("v0.2", s, a, "correct") for s in NEW_TO_V2 for a in ("C", "C-reader-only")}
    assert f"it gets {count('v0.2', 'probe', 'C', 'correct')} right. On the new 80, written on the same plan, it got {right['probe2', 'C']}." in decisions
    assert (f"That got {right['probe2', 'C-reader-only']} of the 80 right, against {right['probe2', 'C']} for the whole system, "
            f"and {right['vitaminc', 'C-reader-only']} of the 200, against {right['vitaminc', 'C']}.") in decisions
    assert f"there were {whole} false approvals with them and {alone} without" in decisions


def test_the_comparisons_without_figures():
    for split in NEW_TO_V2:
        ours = run("v0.2", split, "C")["score"]
        assert ours["supported_retained"]["count"] > count("v0.2", split, "B", "supported_retained")              # it keeps more true claims than the prompt
        assert ours["pairs_correct"]["rate"] < 0.85 and ours["supported_retained"]["rate"] < 0.9 and ours["false_approvals"]["count"]      # it misses its targets
        assert duel(split, ("v0.2", "B"), version="v0.2")["chance"] > 0.05                                                                  # the lead in right verdicts may be luck
    assert duel("vitaminc", ("v0.2", "B"), SUPPORTED, "v0.2")["chance"] < 0.05                                                      # more than luck
    assert count("v0.2", "vitaminc", "C-reader-only", "correct") >= count("v0.2", "vitaminc", "C", "correct")     # the model does as well alone
