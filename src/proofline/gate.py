"""The release gate. It reads the published results, so it needs no model and runs on every push.

    proofline manifest      write down what this release has to show, before it is measured
    proofline gate          hold what is there against what was written down

A gate that compares only what it finds can be passed by leaving things out. So the list comes first. The manifest,
`releases/<version>.json`, names every set with a fingerprint of its cases and one of its answers, every run on it and how
often it is repeated, the code, the scorer, the models and the prompts, and the runs of the last version to compare with.
All of it has to be there, complete, and made after the manifest was committed. What is missing blocks a release, and so
does a result that nobody announced. A sealed set from somebody else that was opened has to be published too, however it went.

One more thing blocks: a false claim that the last release stopped and this one approves. One is enough, however many
other cases got better, because an approval is the only verdict that nobody looks at again. This rule reads only the sets
that may be used for tuning. A gate needs cases that one is allowed to fix, and a system tuned until it passes the fresh
sets would leave nothing to measure with.
"""
from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import boundaries, break_eval, keel_eval, planted, rewrite_eval, sealed
from .approaches import models_used, prompts_used
from .forms import evaluate as forms_eval
from .forms import outside
from .llm import Models
from .model import LABELS, SUPPORTED
from .report import BEFORE, CURRENT, FRESH
from .runner import KEPT_ELSEWHERE, ROOT, SYSTEM, code_id, fingerprint, git, load_answers, paths, read_jsonl
from .stats import score

TUNED_ON = ("starter", "development", "validation", "probe", "probe2", "probe3", "aimed", "stress", "brief", "long", "vitaminc-dev", "vitaminc", "vitaminc2", "ragtruth-dev")
PARTS = ("C-in-full", "C-reader-only", "C-brief-reader", "C-rules-only", "C-one-question", "C-no-objections", "C-no-notes", "C-whole-line")
# What a release has to show at the very least. (runs of this version, runs of the last one), each with its number of repeats.
Wanted = dict[str, tuple[dict[str, int], dict[str, int]]]
WANTED: Wanted = {**{split: ({"C": 1}, {"C": 1}) for split in (*TUNED_ON, "test")},
                  **{split: ({"C": 3, "B": 3, "A": 1, **dict.fromkeys(PARTS, 1)}, {"C": 3}) for split in FRESH}}


@dataclass(frozen=True)
class Other:
    """A result that is no run over a set of claims."""
    path: str
    module: str                                         # the code that makes it
    inputs: tuple[str, ...]                             # the files it is measured on
    gaps: Callable[[dict[str, Any]], list[str]]         # why it is not complete, or not fit to be published


def _sweep_gaps(result: dict[str, Any]) -> list[str]:
    return [] if sum(result["rows"].values()) == 63_054 else [f"covers {sum(result['rows'].values()):,} of 63,054 rows"]


OTHERS = [
    Other("runs/keel.json", "keel_eval", ("evals/keel/*.json",), keel_eval.gaps), Other("runs/rewrite.json", "rewrite_eval", ("evals/rewrite/*.json",), rewrite_eval.gaps),
    Other("runs/forms.json", "forms/evaluate", ("sandbox/expected.json", "sandbox/profiles/*", "sandbox/forms/*", "starter/form.html"), forms_eval.gaps),
    *(Other(f"runs/{name}.json", "forms/outside", (f"sandbox/{key}.json", "sandbox/profiles/*"), outside.gaps) for name, key in (("outside-2", "outside-2"), ("outside-1-again", "outside-1"))),
    Other("runs/boundaries.json", "boundaries", (), boundaries.gaps), Other("runs/planted.json", "planted", ("evals/keel/*.json",), planted.gaps),
    Other("runs/sweep.json", "engine", (), _sweep_gaps), Other(f"runs/{CURRENT}/break.json", "break_eval", ("evals/break/*.json",), break_eval.gaps),
]


def _files(patterns: tuple[str, ...], root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): fingerprint(p) for pattern in patterns for p in sorted(root.glob(pattern)) if p.is_file()}


# --- before measuring ---------------------------------------------------------------------------------------------------

def manifest(models: Models, wanted: Wanted = WANTED, others: list[Other] = OTHERS, root: Path = ROOT) -> dict[str, Any]:
    if models.conflict is None:
        raise ValueError("The conflict model is not loaded, so the manifest cannot name it.")
    last = json.loads((root / f"runs/{BEFORE}/starter-C-t1.json").read_text("utf-8"))
    sets = {}
    for split, (now, before) in wanted.items():
        cases, answers = paths(split, root)
        there = cases.exists() and answers.exists()       # a fresh set is written after the code is frozen, and its fingerprints are added then
        sets[split] = {"cases": len(read_jsonl(cases)) if there else None, "cases_sha256": fingerprint(cases) if there else None, "answers_sha256": fingerprint(answers) if there else None,
                       "runs": now, "runs_before": before}
    names = sorted({name for now, _ in wanted.values() for name in now})
    return {
        "version": CURRENT, "before": BEFORE,
        "code": {module: code_id(module) for module in sorted({"approaches", "stats", *(o.module for o in others)})},
        "approaches": {name: {"models": models_used(name, models), "prompts": prompts_used(name)} for name in names},
        "last_version": {"code": last["code"]["id"], "models": last["models"], "prompts": last["prompts"]},
        "sets": sets, "others": {o.path: _files(o.inputs, root) for o in others},
    }


# --- afterwards ---------------------------------------------------------------------------------------------------------

def blockers(wanted: Wanted = WANTED, others: list[Other] = OTHERS, root: Path = ROOT) -> list[str]:
    """Every reason not to release. An empty list is the only way through."""
    path = root / f"releases/{CURRENT}.json"
    if not path.exists():
        return [f"{path.relative_to(root).as_posix()} is missing, so nothing says what this release has to show."]
    plan = json.loads(path.read_text("utf-8"))
    return [*_promises(plan, wanted, others), *_inputs(plan, wanted, others, root), *_runs(plan, root), *_other_results(plan, others, root), *_unannounced(plan, others, root), *_slipped(plan, root), *sealed.gaps(root)]


def _promises(plan: dict[str, Any], wanted: Wanted, others: list[Other]) -> Iterator[str]:
    """The manifest may promise more than the gate asks for, and never less."""
    if (plan.get("version"), plan.get("before")) != (CURRENT, BEFORE):
        yield f"The manifest is for {plan.get('version')} after {plan.get('before')}, and this is {CURRENT} after {BEFORE}."
    for split, needed in wanted.items():
        entry = plan["sets"].get(split)
        if entry is None:
            yield f"The manifest leaves out the set {split}."
            continue
        for title, runs, asked in (("", entry["runs"], needed[0]), (f"{BEFORE} ", entry["runs_before"], needed[1])):
            for approach, times in asked.items():
                if runs.get(approach, 0) < times:
                    yield f"The manifest promises {runs.get(approach, 0)} runs of {title}{approach} on {split} and {times} are needed."
    for other in others:
        if other.path not in plan["others"]:
            yield f"The manifest leaves out {other.path}."


def _inputs(plan: dict[str, Any], wanted: Wanted, others: list[Other], root: Path) -> Iterator[str]:
    for module, made in plan["code"].items():
        if code_id(module) != made:
            yield f"The code of {module} is not the one in the manifest."
    for split, entry in plan["sets"].items():
        for what, file in zip(("cases", "answers"), paths(split, root), strict=True):
            if entry[f"{what}_sha256"] is None:
                yield f"The set {split} was never written."
                break
            sha = fingerprint(file) if file.exists() else _on_record(split, file, root)
            if sha is None:
                yield f"The {what} of {split} are missing."
            elif sha != entry[f"{what}_sha256"]:
                yield f"The {what} of {split} are not the ones in the manifest."
    for other in others:
        for name in sorted(plan["others"].get(other.path, {}).items() ^ _files(other.inputs, root).items()):
            yield f"{name[0]}, which {other.path} is measured on, is not as in the manifest."


def _on_record(split: str, file: Path, root: Path) -> str | None:
    """Texts that belong to others are not in the repository. Their fingerprint is, and whoever has the texts can compare it."""
    known = root / "benchmark/external.json"
    return json.loads(known.read_text("utf-8")).get(file.name) if split in KEPT_ELSEWHERE and known.exists() else None


def _runs(plan: dict[str, Any], root: Path) -> Iterator[str]:
    for split, entry in plan["sets"].items():
        cases, answers = paths(split, root)
        if not answers.exists() or not cases.exists() and split not in KEPT_ELSEWHERE:
            continue                                # reported with the inputs
        labels = load_answers(split, root)
        ids = {c["id"] for c in (read_jsonl(cases) if cases.exists() else labels)}
        for version, key in ((CURRENT, "runs"), (BEFORE, "runs_before")):
            for approach, times in entry[key].items():
                for trial in range(1, times + 1):
                    name = f"runs/{version}/{split}-{approach}-t{trial}.json"
                    if not (root / name).exists():
                        yield f"{name} is missing."
                        continue
                    result = json.loads((root / name).read_text("utf-8"))
                    yield from (f"{name} {why}." for why in _run_gaps(result, plan, split, approach, trial, version, ids, labels))


def _run_gaps(result: dict[str, Any], plan: dict[str, Any], split: str, approach: str, trial: int, version: str, ids: set[str], labels: list[dict[str, Any]]) -> Iterator[str]:
    now, entry, rows = version == CURRENT, plan["sets"][split], result.get("rows", {})
    made = {"code": plan["code"]["approaches"], **plan["approaches"].get(approach, {})} if now else plan["last_version"]
    if (result.get("split"), result.get("approach"), result.get("trial")) != (split, approach, trial):
        yield "holds another run than its name says"
    yield from _made(result, made["code"])
    if result.get("dataset_sha256") != entry["cases_sha256"]:
        yield "was made on other cases"
    if now and result.get("answers_sha256") != entry["answers_sha256"]:
        yield "was scored with other answers"
    if now and result.get("scorer") != plan["code"]["stats"]:
        yield "was scored by another scorer"
    if sorted(result.get("models", [])) != sorted(made.get("models", [])) or sorted(result.get("prompts", [])) != sorted(made.get("prompts", [])):
        yield "names other models or prompts than the manifest"
    if missing := ids - set(rows):
        yield f"leaves out {len(missing)} of {len(ids)} cases"
    if strangers := set(rows) - ids:
        yield f"holds {len(strangers)} cases that are not in the set"
    if unread := [i for i, row in rows.items() if row.get("verdict") not in LABELS]:
        yield f"has no verdict for {len(unread)} cases"
    if set(rows) == ids and not unread and json.loads(json.dumps(score(labels, rows))) != result.get("score"):
        yield "does not have the score that today's answers give"
    if now and not _announced(result, plan, lambda past: past["sets"].get(split) == entry and past["code"]["approaches"] == made["code"]):
        yield "was made before the manifest promised it"


def _made(result: dict[str, Any], code: str) -> Iterator[str]:
    if (result.get("code") or {}).get("id") != code:
        yield "was made by other code"
    if result.get("uncommitted") is None:
        yield "was made where git could not say whether everything was saved"
    elif result["uncommitted"]:
        yield f"was made with unsaved changes in {', '.join(result['uncommitted'])}"


def _announced(result: dict[str, Any], plan: dict[str, Any], same: Callable[[dict[str, Any]], bool]) -> bool:
    """Did the commit that a result was made at already hold this promise? A plan that is written after the results proves nothing."""
    text = git("show", f"{result.get('commit')}:releases/{plan['version']}.json")
    return bool(text) and same(json.loads(text))


def _other_results(plan: dict[str, Any], others: list[Other], root: Path) -> Iterator[str]:
    for other in others:
        if not (root / other.path).exists():
            yield f"{other.path} is missing."
            continue
        result = json.loads((root / other.path).read_text("utf-8"))
        code, inputs = plan["code"].get(other.module, ""), plan["others"].get(other.path)
        yield from (f"{other.path} {why}." for why in (*_made(result, code), *other.gaps(result)))
        if not _announced(result, plan, lambda past, o=other, c=code, i=inputs: past["others"].get(o.path) == i and past["code"].get(o.module) == c):
            yield f"{other.path} was made before the manifest promised it."


def _unannounced(plan: dict[str, Any], others: list[Other], root: Path) -> Iterator[str]:
    """A fourth repeat that nobody planned may be the one that came out best."""
    known = {f"runs/{CURRENT}/{split}-{approach}-t{trial}.json" for split, entry in plan["sets"].items() for approach, times in entry["runs"].items() for trial in range(1, times + 1)}
    for path in sorted((root / "runs" / CURRENT).glob("*.json")):
        if (name := path.relative_to(root).as_posix()) not in known | {o.path for o in others}:
            yield f"{name} is not in the manifest."


def newly_approved(answers: list[dict[str, Any]], old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[str]:
    """False claims that some repeat of the new version approves and no repeat of the old one did."""
    def approved(runs: list[dict[str, Any]]) -> set[str]:
        return {i for run in runs for i, row in run["rows"].items() if row.get("verdict") == SUPPORTED and not row.get("error")}
    slipped = approved(new) - approved(old)
    return [a["id"] for a in answers if a["verdict"] != SUPPORTED and a["id"] in slipped]


def _slipped(plan: dict[str, Any], root: Path) -> Iterator[str]:
    for split in (s for s in TUNED_ON if s in plan["sets"]):
        entry, there = plan["sets"][split], paths(split, root)[1].exists()
        files = [[root / f"runs/{version}/{split}-C-t{t}.json" for t in range(1, entry[key].get("C", 0) + 1)] for version, key in ((BEFORE, "runs_before"), (CURRENT, "runs"))]
        if not there or not all(p.exists() for group in files for p in group):
            continue                                # blocked already: a missing run is reported above
        old, new = ([json.loads(p.read_text("utf-8")) for p in group] for group in files)
        answers = load_answers(split, root)
        families = {a["id"]: a["family"] for a in answers}
        yield from (f"{split}: {BEFORE} stopped the false claim {i} ({families[i]}) and {CURRENT} approves it." for i in newly_approved(answers, old, new))


def write(models: Models) -> Path:
    if changed := git("status", "--porcelain", "--untracked-files=all", "--", *SYSTEM):
        raise ValueError("Commit first. The manifest describes what is saved:\n" + changed)
    target = ROOT / f"releases/{CURRENT}.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(manifest(models), indent=1) + "\n", "utf-8", newline="\n")
    return target


__all__ = ["OTHERS", "WANTED", "Other", "blockers", "manifest", "newly_approved", "write"]
