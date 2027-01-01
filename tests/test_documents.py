"""README.md, DECISIONS.md and the front page also state results in words. Those sentences have to match the run files, like the tables."""
import json

from proofline.model import SUPPORTED
from proofline.report import (
    FASTER,
    FOLLOW_UPS,
    FRESH,
    duel,
    head_to_head,
    pooled,
    run,
    saved,
    seconds,
    trials,
)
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
    assert f"got {count('v0.1', 'test', 'C', 'correct')} of 48 verdicts right on its locked test, and on new cases one careful prompt to a small model beat it" in readme
    assert max(r["score"]["correct"]["count"] for r in trials("v0.1", "probe", "C")) < min(r["score"]["correct"]["count"] for r in trials("v0.1", "probe", "B"))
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
    decisions = words("DECISIONS.md")
    lines, false, right, approved, kept = on_new_lines("C")
    _, _, alone, slipped, kept_alone = on_new_lines("C-reader-only")
    assert right == alone and f"Over the {lines} new résumé lines the whole system and the grounding model alone each got {right} right." in decisions
    assert f"{approved} of {false} false lines was approved and {kept} of {lines - false} true ones were kept, without them {slipped} and {kept_alone}." in decisions
    theirs, without = (run("v0.3", "vitaminc2", a)["score"] for a in ("C", "C-reader-only"))
    assert f"There {theirs['correct']['count']} of {theirs['cases']} were right with the checks and {without['correct']['count']} without, and {theirs['false_approvals']['count']} false claims were approved either way." in decisions
    assert theirs["false_approvals"]["count"] == without["false_approvals"]["count"]
    assert round(1 / duel("vitaminc2", ("v0.3", "C-reader-only"), version="v0.3")["chance"]) == 7 and "one time in seven" in decisions


def test_the_third_version_led_the_prompt_and_not_the_second_version():
    readme = words("README.md")
    fresh = [r["score"] for r in trials("v0.3", "probe3", "C")]
    assert len(fresh) == 3 and not any(s["false_approvals"]["count"] for s in fresh) and fresh[0]["false_approvals"]["of"] == 41
    assert "Version 0.3 approved none of the 41 false claims in its fresh test" in readme
    assert duel("probe3", ("v0.3", "B"), version="v0.3")["chance"] < 0.05
    assert count("v0.3", "probe3", "C", "correct") <= count("v0.2", "probe3", "C", "correct")                      # no better on new lines


def cells(version, split, approach="C"):
    return [f"{r['count']}/{r['of']}" for r in (run(version, split, approach)["score"][key] for key in ("correct", "false_approvals"))]


def test_the_fourth_version_beside_the_third():
    readme, page, demo, decisions = words("README.md"), words("web/app/page.tsx"), words("docs/DEMO.md"), words("DECISIONS.md")
    for name, split in (("Fourth fresh set", "probe4"), ("Claims by other people, third sample", "vitaminc3"), ("Sentences by AI, marked by people", "ragtruth")):
        assert f"| {name} | {' | '.join(cells('v0.3', split) + cells('v0.4', split))} |" in decisions
    said = {(v, s): {i: row["verdict"] for i, row in run(v, s, "C")["rows"].items()} for v in ("v0.3", "v0.4") for s in FRESH}
    assert all(said["v0.3", s] == said["v0.4", s] for s in ("probe4", "vitaminc3")) and "On the first two sets the two give the same verdict every time" in readme
    assert f"it got {count('v0.4', 'ragtruth', 'C', 'correct')} right instead of {count('v0.3', 'ragtruth', 'C', 'correct')}, which can be luck" in readme and duel("ragtruth", ("v0.3", "C"))["chance"] > 0.05
    wrong = [run("v0.4", s, "C")["score"]["false_approvals"] for s in FRESH]
    assert "**It still approves false claims**: " + ", ".join(f"{w['count']} of {w['of']}" for w in wrong[:2]) + f" and {wrong[2]['count']} of {wrong[2]['of']}" in readme and wrong[2]["rate"] > 0.2
    every = pooled("v0.4", "C")
    approved, kept = every["false_approvals"], every["supported_retained"]
    assert f"On {every['cases']} claims that were new to it, version 0.4 approved {approved['count']} of the {approved['of']} false ones and kept {kept['count']} of the {kept['of']} true ones" in page
    assert f"It still approved {approved['count']} of {approved['of']} false ones" in demo


def test_the_prompt_is_cheaper_and_keeps_less():
    readme, ours, prompt = words("README.md"), pooled("v0.4", "C"), pooled("v0.4", "B")
    a, b = (s["false_approvals"] for s in (ours, prompt))
    assert f"approved fewer false claims: {b['count']} of {b['of']} against {a['count']}." in readme and b["count"] < a["count"]
    a, b = (s["supported_retained"] for s in (ours, prompt))
    assert f"It kept {b['count']} of {b['of']}, and Proofline {a['count']}." in readme
    assert [round(ours["latency_ms"][p] / prompt["latency_ms"][p]) for p in ("p50", "p95")] == [3, 5] and "answers three to five times as fast" in readme


def test_the_target_for_speed():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    pairs, every = saved(("probe4",)), saved()
    assert f"On the fresh pairs it is {pairs:.0%}, and over all three sets nothing" in readme and f"On the fourth fresh set it fell by {pairs:.0%}, and over all three sets it did not fall" in decisions
    assert every < 0.02 and pairs < FASTER
    again = [sum(any(step["stage"] in FOLLOW_UPS for step in row["trace"]) for row in run("v0.4", s, "C")["rows"].values()) for s in FRESH]
    of = [run("v0.4", s, "C")["score"]["cases"] for s in FRESH]
    assert f"{again[0]} of the {of[0]} claims in our own set needed one, against {again[1]} of {of[1]} and {again[2]} of {of[2]} in the others" in decisions
    whole, without = run("v0.4", "probe4", "C"), run("v0.4", "probe4", "C-one-question")
    assert all(whole["rows"][i]["verdict"] == row["verdict"] for i, row in without["rows"].items())
    assert f"the 95th percentile falls from {seconds(whole['score']['latency_ms']['p95'])[:-2]} to {seconds(without['score']['latency_ms']['p95'])[:-2]} seconds" in decisions
    before = [(v, s, a) for v, s in (("v0.2", "probe2"), ("v0.3", "probe3")) for a in ("C", "C-one-question")]
    stopped = [count(*key, "false_approvals") for key in before]
    assert stopped[1] - stopped[0] + stopped[3] - stopped[2] == 2 and "On the two sets before, it had stopped two false claims" in decisions


def with_and_without(sets):
    """The whole system and the grounding model alone, each version on the sets that were new to it: right, false approved, true kept, and who stood alone in stopping a false claim."""
    whole, alone, of, only = [0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0]
    for version, split in sets:
        ours, reader = (run(version, split, a)["rows"] for a in ("C", "C-reader-only"))
        for a in load_answers(split):
            true, said = a["verdict"] == SUPPORTED, [rows[a["id"]]["verdict"] for rows in (ours, reader)]
            of = [of[0] + 1, of[1] + (not true), of[2] + true]
            for sums, v in zip((whole, alone), said, strict=True):
                sums[0], sums[1], sums[2] = sums[0] + (v == a["verdict"]), sums[1] + (v == SUPPORTED and not true), sums[2] + (v == SUPPORTED and true)
            if not true and SUPPORTED in said and said[0] != said[1]:
                only[said[0] == SUPPORTED] += 1
    return whole, alone, of, only


def test_what_the_checks_add_to_the_model():
    readme, page, decisions = words("README.md"), words("web/app/page.tsx"), words("DECISIONS.md")
    whole, alone, of, only = with_and_without((("v0.2", "probe2"), ("v0.3", "probe3"), ("v0.3", "aimed"), ("v0.4", "probe4")))
    for name, sums in (("The whole system", whole), ("The grounding model alone", alone)):
        assert f"| {name} | {' | '.join(f'{n}/{m}' for n, m in zip(sums, of, strict=True))} |" in decisions
    assert f"{whole[1]} of {of[1]} false claims were approved with them and {alone[1]} by the grounding model alone" in readme
    assert f"of {of[1]} false claims about résumés and a plant, {whole[1]} got through with them and {alone[1]} with the grounding model alone" in page
    assert only == [9, 1] and "Nine false claims were stopped by the checks alone, and one was approved because of them" in decisions
    assert round(1 / head_to_head([True] * only[0] + [False] * only[1], [False] * only[0] + [True] * only[1])["chance"], -1) == 50 and "one time in fifty" in decisions
    theirs, reader, others, _ = with_and_without((("v0.2", "vitaminc"), ("v0.3", "vitaminc2"), ("v0.4", "vitaminc3")))
    assert f"{theirs[1]} of {others[1]} false ones were approved with the checks and {reader[1]} without" in decisions
    assert f"{theirs[0]} of {others[0]} verdicts are right with them and {reader[0]} without" in decisions
    assert f"they stop no more false ones, {theirs[1]} of {others[1]} against {reader[1]}" in readme and theirs[1] >= reader[1] and "they stop no more false ones" in page
    newest = [count("v0.4", "vitaminc3", a, "correct") for a in ("C", "C-reader-only", "C-no-notes")]
    assert f"{newest[0]} against {newest[1]}, where the model alone refuses more true claims" in decisions and f"without these notes it is {newest[2]}" in decisions
    assert f"in the newest sample {newest[0]} verdicts are right with them and {newest[1]} without" in readme and duel("vitaminc3", ("v0.4", "C-reader-only"))["chance"] < 0.05


def test_the_checks_decide_the_plant_tools():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    plant = json.loads((ROOT / "runs/keel.json").read_text("utf-8"))["v2"]
    with_them, without = plant["bound"]["ready"], plant["model"]["ready"]
    assert f"{with_them['count']} of {with_them['of']} calls right with them, {without['count']} without" in readme
    assert f"falls from 17 of {without['of']} calls to {without['count']}" in decisions


def test_forms_by_strangers():
    readme = words("README.md")
    result = json.loads((ROOT / "runs/outside-2.json").read_text("utf-8"))
    s = result["summary"]
    assert f"On {s['forms']} pages it had never seen, it entered {s['known_entered']['count']} of {s['known_entered']['of']} known answers, none of them wrongly, sent nothing and ticked no consent box" in readme
    assert not s["known_wrong"] and not s["sent"] and not s["boxes_ticked"] and f"into {s['unknown_guessed']} fields that it should have left open" in readme
    guessed = [f["asks"] for r in result["results"] if r["browser"] == "chromium" for f in r["fields"] if f["result"] == "guessed"]
    others = sum("to be told" in asks or "parents" in asks for asks in guessed)
    assert len(guessed) == s["unknown_guessed"] and f"{others} of them ask about somebody else, such as the parents" in readme


def test_the_generated_tests():
    readme, decisions = words("README.md"), words("DECISIONS.md")
    limits, planted = (json.loads((ROOT / f"runs/{name}.json").read_text("utf-8")) for name in ("boundaries", "planted"))
    assert limits["right"] == limits["pairs"] and f"{limits['pairs']:,} generated pairs of limits come out right" in readme and f"All {limits['pairs']:,} pairs are right" in decisions
    mistakes, passed = (sum(planted[what][key] for what in ("sentences", "calls and questions")) for key in ("planted", "passed"))
    assert not passed and f"{mistakes:,} mistakes were planted in right answers" in readme and f"Of {mistakes:,} planted mistakes" in decisions
