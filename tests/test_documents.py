"""README.md, DECISIONS.md and the front page also state results in words. Those sentences have to match the run files, like the tables."""
import json

from proofline.model import SUPPORTED
from proofline.report import duel, run, trials
from proofline.runner import ROOT, load_answers, paths, read_jsonl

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
    decisions = words("DECISIONS.md")
    whole, alone = count("v0.2", "probe2", "C", "false_approvals"), count("v0.2", "probe2", "C-reader-only", "false_approvals")
    right = {(s, a): count("v0.2", s, a, "correct") for s in NEW_TO_V2 for a in ("C", "C-reader-only")}
    assert f"it gets {count('v0.2', 'probe', 'C', 'correct')} right. On the new 80, written on the same plan, it got {right['probe2', 'C']}." in decisions
    assert (f"That got {right['probe2', 'C-reader-only']} of the 80 right, against {right['probe2', 'C']} for the whole system, "
            f"and {right['vitaminc', 'C-reader-only']} of the 200, against {right['vitaminc', 'C']}.") in decisions
    assert f"there were {whole} false approvals with them and {alone} without" in decisions


def test_the_table_that_sets_both_versions_side_by_side():
    decisions = words("DECISIONS.md")
    for name, split in (("Joined facts, built with", "brief"), ("Long lines, built with", "long"), ("Third fresh set", "probe3"), ("Aimed set, new", "aimed"), ("Claims by other people, second sample", "vitaminc2")):
        cells = [f"{r['count']}/{r['of']}" for v in ("v0.2", "v0.3") for r in (run(v, split, "C")["score"][key] for key in ("correct", "false_approvals"))]
        assert f"| {name} | {' | '.join(cells)} |" in decisions
    before, now = (run(v, "test", "C")["score"] for v in ("v0.2", "v0.3"))
    assert all(before[k]["count"] == now[k]["count"] for k in ("correct", "false_approvals"))
    assert (f"both got {now['correct']['count']} of {now['cases']} right and approved {now['false_approvals']['count']} of {now['false_approvals']['of']} false claims") in decisions


def on_new_lines(approach):
    """Right verdicts, false lines approved and true ones kept, over the résumé lines that v0.3 had never seen."""
    right = approved = kept = lines = false = 0
    for split in ("probe3", "aimed"):
        rows, resume = run("v0.3", split, approach)["rows"], {c["id"] for c in read_jsonl(paths(split)[0]) if c["domain"] == "resume"}
        for a in load_answers(split):
            if a["id"] in resume:
                said, supported = rows[a["id"]]["verdict"], a["verdict"] == SUPPORTED
                lines, false = lines + 1, false + (not supported)
                right, approved, kept = right + (said == a["verdict"]), approved + (said == SUPPORTED and not supported), kept + (said == SUPPORTED and supported)
    return lines, false, right, approved, kept


def test_the_rule_about_the_checks_was_answered_with_the_right_figures():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    lines, false, right, approved, kept = on_new_lines("C")
    _, _, alone, slipped, kept_alone = on_new_lines("C-reader-only")
    assert right == alone and f"Over the {lines} new résumé lines the whole system and the grounding model alone each got {right} right." in decisions
    assert f"{approved} of {false} false lines was approved and {kept} of {lines - false} true ones were kept, without them {slipped} and {kept_alone}." in decisions
    assert f"On {lines} new résumé lines the model alone does as well as the whole system" in readme
    theirs, without = (run("v0.3", "vitaminc2", a)["score"] for a in ("C", "C-reader-only"))
    assert f"the whole system got {theirs['correct']['count']} right and the model alone {without['correct']['count']}, which can still be chance" in readme
    assert f"There {theirs['correct']['count']} of {theirs['cases']} were right with the checks and {without['correct']['count']} without, and {theirs['false_approvals']['count']} false claims were approved either way." in decisions
    assert theirs["false_approvals"]["count"] == without["false_approvals"]["count"]
    assert round(1 / duel("vitaminc2", ("v0.3", "C-reader-only"), version="v0.3")["chance"]) == 7 and "one time in seven" in decisions
    plant = json.loads((ROOT / "runs/keel.json").read_text("utf-8"))["v2"]
    assert f"{plant['bound']['ready']['count']} of {plant['bound']['ready']['of']} calls right with them and {plant['model']['ready']['count']} without" in decisions


def test_what_is_said_about_the_third_version():
    readme, page, demo = words("README.md"), words("web/app/page.tsx"), words("docs/DEMO.md")
    fresh = [r["score"] for r in trials("v0.3", "probe3", "C")]
    assert len(fresh) == 3 and not any(s["false_approvals"]["count"] for s in fresh) and fresh[0]["false_approvals"]["of"] == 41
    assert "**It approved none of the 41 false claims in the fresh pairs**, in three runs" in readme and "none of the 41 false claims in the newest pairs" in page and "none of 41 false claims on new pairs" in demo
    first = fresh[0]
    assert round(first["false_approvals"]["interval95"][1] * 100) == 9 and "as high as 9%" in readme
    assert f"(it got {first['pairs_correct']['rate']:.0%}) and 90% of true claims kept ({first['supported_retained']['rate']:.0%})" in readme
    assert f"it refused {first['supported_retained']['of'] - first['supported_retained']['count']} of the {first['supported_retained']['of']} true ones" in page
    assert duel("probe3", ("v0.3", "B"), version="v0.3")["chance"] < 0.05 and f"{across_repeats('v0.3', 'probe3', 'C')} right against {across_repeats('v0.3', 'probe3', 'B')}" in readme
    assert count("v0.3", "probe3", "C", "correct") <= count("v0.2", "probe3", "C", "correct")                      # no better on new lines
    assert f"there v0.2 got {count('v0.2', 'aimed', 'C', 'correct')} of 60 right and v0.3 got {count('v0.3', 'aimed', 'C', 'correct')}" in readme
    others = run("v0.3", "vitaminc2", "C")["score"]["false_approvals"]
    assert f"{others['count']} of the {others['of']} by other people in the table above" in readme
