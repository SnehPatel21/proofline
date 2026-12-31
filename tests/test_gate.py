"""A small release in a folder of its own, and every way to spoil it."""
import json
import shutil
from copy import deepcopy
from pathlib import Path

import pytest

from fakes import models
from proofline import gate, runner
from proofline.gate import BEFORE, CURRENT, Other, blockers, manifest
from proofline.runner import code_id, fingerprint
from proofline.stats import score

WANTED = {"probe": ({"C": 2, "A": 1}, {"C": 1}), "starter": ({"C": 1}, {"C": 1})}
CASES = [{"id": f"c-{i}", "proposal": "x", "evidence": {}} for i in range(1, 5)]
ANSWERS = [{"id": f"c-{i}", "family": f"resume/{(i + 1) // 2}", "phenomenon": "number", "verdict": v} for i, v in enumerate(("supported", "contradicted", "supported", "insufficient"), 1)]
RIGHT = {a["id"]: a["verdict"] for a in ANSWERS}
OTHERS = [Other("runs/extra.json", "stats", ("evals/*.json",), lambda r: [] if r["done"] else ["is only half done"])]


def put(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(v) + "\n" for v in value) if isinstance(value, list) else json.dumps(value), "utf-8")


def change(path: Path, edit):
    value = json.loads(path.read_text("utf-8"))
    edit(value)
    put(path, value)


@pytest.fixture
def release(tmp_path, monkeypatch):
    """Two sets, all runs right, and a git history that knows one commit: the one with the manifest."""
    for split in WANTED:
        for file, rows in zip(runner.paths(split, tmp_path), (CASES, ANSWERS), strict=True):
            put(file, rows)
    put(tmp_path / "evals/questions.json", {"q": 1})
    history, ready = {}, models(conflict=lambda _: True)
    ready.conflict.__dict__["name"] = "conflict"
    monkeypatch.setattr(gate, "git", lambda *args: history.get(args[1].split(":")[0]) if args[0] == "show" else "")

    def result(split, approach, trial, version, verdicts=RIGHT):
        rows = {i: {"verdict": v, "latency_ms": 5.0} for i, v in verdicts.items()}
        now = version == CURRENT
        made = {"models": plan["approaches"][approach]["models"], "prompts": plan["approaches"][approach]["prompts"]} if now else {"models": ["old"], "prompts": ["old"]}
        cases, answers = runner.paths(split, tmp_path)
        return {"split": split, "approach": approach, "trial": trial, "commit": "planned", "code": {"module": "approaches", "id": code_id("approaches") if now else "old code"}, "uncommitted": [],
                "dataset_sha256": fingerprint(cases), "answers_sha256": fingerprint(answers), "scorer": code_id("stats"), **made, "rows": rows, "score": json.loads(json.dumps(score(runner.load_answers(split, tmp_path), rows)))}

    put(tmp_path / f"runs/{BEFORE}/starter-C-t1.json", {"code": {"id": "old code"}, "models": ["old"], "prompts": ["old"]})
    plan = manifest(ready, WANTED, OTHERS, tmp_path)
    put(tmp_path / f"releases/{CURRENT}.json", plan)
    history["planned"] = json.dumps(plan)
    for split, (now, before) in WANTED.items():
        for version, runs in ((CURRENT, now), (BEFORE, before)):
            for approach, times in runs.items():
                for trial in range(1, times + 1):
                    put(tmp_path / f"runs/{version}/{split}-{approach}-t{trial}.json", result(split, approach, trial, version))
    put(tmp_path / "runs/extra.json", {"done": True, "commit": "planned", "code": {"module": "stats", "id": code_id("stats")}, "uncommitted": []})
    return Release(tmp_path, result, history)


class Release:
    def __init__(self, root, result, history):
        self.root, self.result, self.history = root, result, history

    def __truediv__(self, name):
        return self.root / name

    def blockers(self):
        return blockers(WANTED, OTHERS, self.root)


NOW, THEN = f"runs/{CURRENT}", f"runs/{BEFORE}"


def test_a_complete_release_passes(release):
    assert release.blockers() == []


@pytest.mark.parametrize("name", [f"{NOW}/probe-C-t1.json", f"{NOW}/probe-C-t2.json", f"{NOW}/probe-A-t1.json", f"{NOW}/starter-C-t1.json", f"{THEN}/probe-C-t1.json", f"{THEN}/starter-C-t1.json", "runs/extra.json"])
def test_whatever_is_missing_blocks(release, name):
    """In v0.3 a set without a comparison was skipped, so deleting the comparison passed the gate."""
    (release / name).unlink()
    assert release.blockers() == [f"{name} is missing."]


def test_without_a_manifest_nothing_passes(release):
    (release / f"releases/{CURRENT}.json").unlink()
    assert "nothing says" in release.blockers()[0]


def test_a_changed_label_blocks_even_if_it_makes_the_score_better(release):
    path = runner.paths("probe", release.root)[1]
    put(path, [a | {"verdict": "contradicted"} if a["id"] == "c-4" else a for a in ANSWERS])
    found = release.blockers()
    assert "The answers of probe are not the ones in the manifest." in found
    assert f"{NOW}/probe-C-t1.json does not have the score that today's answers give." in found and f"{THEN}/probe-C-t1.json does not have the score that today's answers give." in found


def test_a_changed_case_blocks(release):
    put(runner.paths("probe", release.root)[0], [CASES[0] | {"proposal": "y"}, *CASES[1:]])
    assert "The cases of probe are not the ones in the manifest." in release.blockers()


@pytest.mark.parametrize(("spoil", "why"), [
    (lambda r: r["rows"].pop("c-2"), "leaves out 1 of 4 cases"), (lambda r: r["rows"].update({"c-9": r["rows"]["c-1"]}), "holds 1 cases that are not in the set"),
    (lambda r: r["rows"]["c-2"].pop("verdict"), "has no verdict for 1 cases"), (lambda r: r["rows"]["c-4"].update(verdict="supported"), "does not have the score that today's answers give"),
    (lambda r: r["score"]["correct"].update(count=3), "does not have the score that today's answers give"), (lambda r: r.update(uncommitted=["src/proofline/facts.py"]), "was made with unsaved changes in src/proofline/facts.py"),
    (lambda r: r.update(uncommitted=None), "was made where git could not say whether everything was saved"), (lambda r: r.update(code={"module": "approaches", "id": "older"}), "was made by other code"),
    (lambda r: r.update(models=["another"]), "names other models or prompts than the manifest"), (lambda r: r.update(prompts=["another@1"]), "names other models or prompts than the manifest"),
    (lambda r: r.update(answers_sha256="x"), "was scored with other answers"), (lambda r: r.update(scorer="x"), "was scored by another scorer"), (lambda r: r.update(dataset_sha256="x"), "was made on other cases"),
    (lambda r: r.update(trial=1), "holds another run than its name says"), (lambda r: r.update(commit="before the plan"), "was made before the manifest promised it"),
])
def test_a_spoiled_run_blocks(release, spoil, why):
    change(release / f"{NOW}/probe-C-t2.json", spoil)
    assert f"{NOW}/probe-C-t2.json {why}." in release.blockers()


def test_one_run_copied_over_another_blocks(release):
    shutil.copy(release / f"{NOW}/probe-C-t1.json", release / f"{NOW}/probe-C-t2.json")
    assert release.blockers() == [f"{NOW}/probe-C-t2.json holds another run than its name says."]


def test_a_result_that_nobody_announced_blocks(release):
    """A fourth repeat may be the one that came out best."""
    put(release / f"{NOW}/probe-C-t3.json", release.result("probe", "C", 3, CURRENT))
    assert release.blockers() == [f"{NOW}/probe-C-t3.json is not in the manifest."]


@pytest.mark.parametrize(("spoil", "why"), [
    (lambda p: p["sets"].pop("probe"), "The manifest leaves out the set probe."), (lambda p: p["sets"]["probe"]["runs"].update(C=1), "The manifest promises 1 runs of C on probe and 2 are needed."),
    (lambda p: p["sets"]["probe"].update(runs_before={}), f"The manifest promises 0 runs of {BEFORE} C on probe and 1 are needed."), (lambda p: p["others"].clear(), "The manifest leaves out runs/extra.json."),
    (lambda p: p.update(before="v0.1"), f"The manifest is for {CURRENT} after v0.1, and this is {CURRENT} after {BEFORE}."), (lambda p: p["code"].update(approaches="older"), "The code of approaches is not the one in the manifest."),
])
def test_a_manifest_cannot_promise_less(release, spoil, why):
    change(release / f"releases/{CURRENT}.json", spoil)
    assert why in release.blockers()


def test_a_set_that_was_planned_and_never_written_blocks(release):
    for path in runner.paths("probe", release.root):
        path.unlink()
    change(release / f"releases/{CURRENT}.json", lambda p: p["sets"]["probe"].update(cases=None, cases_sha256=None, answers_sha256=None))
    assert "The set probe was never written." in release.blockers()


def test_a_plan_written_after_the_results_proves_nothing(release):
    """The answers change, and then the manifest and the scores are quietly brought in line."""
    path = runner.paths("probe", release.root)[1]
    put(path, [a | {"verdict": "contradicted"} if a["id"] == "c-4" else a for a in ANSWERS])
    change(release / f"releases/{CURRENT}.json", lambda p: p["sets"]["probe"].update(answers_sha256=fingerprint(path)))
    for version, approach, trial in ((CURRENT, "C", 1), (CURRENT, "C", 2), (CURRENT, "A", 1), (BEFORE, "C", 1)):
        put(release / f"runs/{version}/probe-{approach}-t{trial}.json", release.result("probe", approach, trial, version))
    assert release.blockers() == [f"{NOW}/probe-{run}.json was made before the manifest promised it." for run in ("C-t1", "C-t2", "A-t1")]


def test_texts_that_belong_to_others_are_held_to_their_fingerprint(release, monkeypatch):
    """The cases of such a set are on the computer that measured it and nowhere else. Its answers and the fingerprint are public."""
    monkeypatch.setattr(gate, "KEPT_ELSEWHERE", ("probe",))
    cases = runner.paths("probe", release.root)[0]
    put(release / "benchmark/external.json", {cases.name: fingerprint(cases)})
    cases.unlink()
    assert release.blockers() == []
    change(release / f"{NOW}/probe-C-t1.json", lambda r: r["rows"].pop("c-2"))
    assert release.blockers() == [f"{NOW}/probe-C-t1.json leaves out 1 of 4 cases."]
    put(release / "benchmark/external.json", {cases.name: "another"})
    assert "The cases of probe are not the ones in the manifest." in release.blockers()
    put(release / "benchmark/external.json", {})
    assert "The cases of probe are missing." in release.blockers()


def test_other_results_have_to_be_complete_and_measured_on_what_was_announced(release):
    change(release / "runs/extra.json", lambda r: r.update(done=False))
    assert release.blockers() == ["runs/extra.json is only half done."]
    put(release / "evals/questions.json", {"q": 2})
    assert "evals/questions.json, which runs/extra.json is measured on, is not as in the manifest." in release.blockers()


def test_one_newly_approved_false_claim_blocks_however_many_others_got_better(release):
    old = RIGHT | {"c-2": "supported", "c-1": "insufficient"}
    put(release / f"{THEN}/probe-C-t1.json", release.result("probe", "C", 1, BEFORE, old))
    put(release / f"{NOW}/probe-C-t2.json", release.result("probe", "C", 2, CURRENT, RIGHT | {"c-4": "supported"}))       # it is enough to slip once in two repeats
    assert release.blockers() == [f"probe: {BEFORE} stopped the false claim c-4 (resume/2) and {CURRENT} approves it."]


def test_an_outage_is_no_approval():
    answers, failed = [{"id": "a", "verdict": "contradicted"}], {"rows": {"a": {"verdict": "supported", "error": "timeout"}}}
    assert gate.newly_approved(answers, [{"rows": {"a": {"verdict": "contradicted"}}}], [failed]) == []


def test_the_real_gate_asks_for_every_set_and_for_the_last_version_too():
    assert set(gate.WANTED) == {*gate.TUNED_ON, *gate.FRESH, "test"} == set(runner.SPLITS)
    assert all(before.get("C") for _, before in gate.WANTED.values()) and all(gate.WANTED[s][0]["C"] >= 3 for s in gate.FRESH)
    assert {o.path for o in gate.OTHERS} >= {"runs/keel.json", "runs/rewrite.json", "runs/forms.json", "runs/boundaries.json", "runs/planted.json"}


def test_the_fingerprint_covers_what_a_verdict_depends_on_and_nothing_else(tmp_path, monkeypatch):
    package = tmp_path / "proofline"
    shutil.copytree(Path(runner.__file__).parent, package, ignore=shutil.ignore_patterns("__pycache__"))
    before = code_id("approaches")
    monkeypatch.setattr(runner, "__file__", str(package / "runner.py"))
    assert runner.code_id("approaches") == before
    for name, matters in {"api.py": False, "report.py": False, "domains/amounts.py": True, "bounds.py": True, "data/keel_catalog.json": True}.items():
        path = package / name
        text = path.read_text("utf-8")
        path.write_text(text + "\n", "utf-8")
        assert (runner.code_id("approaches") != before) == matters, name
        path.write_text(text, "utf-8")


def test_every_kind_of_result_knows_when_it_is_incomplete():
    """The completeness checks themselves, on results with one thing taken away."""
    from proofline import boundaries, break_eval, keel_eval, planted
    from proofline.forms import evaluate as forms
    keel = {"trials": 3, "unanswered": 0, "unread": [], "answers": [{}] * 36, "rows": {n: [{"id": c["id"]} for c in keel_eval.load("tool-selection-v2.json")["cases"]] for n in ("model", "bound")},
            "v2_all_trials": {n: {"ready": {"of": 120}} for n in ("model", "bound")}}
    assert keel_eval.gaps(keel) == []
    for spoil in (lambda r: r.update(trials=1), lambda r: r["rows"]["bound"].pop(), lambda r: r["answers"].pop(), lambda r: r.update(unanswered=1), lambda r: r["unread"].append("?"), lambda r: r["v2_all_trials"]["model"]["ready"].update(of=119)):
        worse = deepcopy(keel)
        spoil(worse)
        assert keel_eval.gaps(worse)
    form = {"results": [{"form": f, "browser": b, "approach": "assistant"} for f in forms.forms() for b in forms.BROWSERS], "summary": {"declarations_ticked": 0, "sent": 0, "misreported": 0}}
    assert forms.gaps(form) == [] and forms.gaps(form | {"results": form["results"][1:]}) and all(forms.gaps(form | {"summary": form["summary"] | {k: 1}}) for k in form["summary"])
    tried = {"rows": {key: {} for key, *_ in break_eval.attempts()}, "failed": []}
    assert break_eval.gaps(tried) == [] and break_eval.gaps(tried | {"failed": ["x"]}) and break_eval.gaps(tried | {"rows": {}})
    count = sum(1 for _ in boundaries.pairs())
    assert boundaries.gaps({"pairs": count, "right": count}) == [] and boundaries.gaps({"pairs": count, "right": count - 1}) and boundaries.gaps({"pairs": 10, "right": 10})
    good = {w: {"planted": 5} for w in ("sentences", "calls and questions")}
    assert planted.gaps(good | {"mistakes_of_the_scorers": []}) == [] and planted.gaps(good | {"mistakes_of_the_scorers": ["x"]}) and planted.gaps(good | {"sentences": {"planted": 0}, "mistakes_of_the_scorers": []})
