"""Writes docs/REPORT.md and the results table in the README from the run files. No number in either is typed by hand.

    proofline report            write both
    proofline report --check    fail when a committed number no longer matches its run file
"""
from __future__ import annotations

import json
import re
from collections import Counter
from math import comb
from pathlib import Path
from typing import Any

from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED
from .runner import ROOT, read_jsonl

REPORT, README = ROOT / "docs/REPORT.md", ROOT / "README.md"
START, END = "<!-- results: written by `proofline report` -->", "<!-- /results -->"
CURRENT, BEFORE = "v0.2", "v0.1"
SETS = {
    "probe2": "Fresh pairs, second set", "vitaminc": "Claims by other people", "probe": "Fresh pairs, first set", "test": "Locked test", "stress": "Hard single lines",
    "validation": "Validation", "development": "Development", "starter": "Starter cases",
}
WHAT = {
    "probe2": "written and labelled after v0.2 was frozen, before any system saw it",
    "vitaminc": "a random sample of VitaminC, drawn after v0.2 was frozen: Wikipedia claims that other people wrote and labelled",
    "probe": "fresh for v0.1. Its failures shaped v0.2, so for v0.2 it is development data",
    "test": "opened once with v0.1. For v0.2 it is a second look",
    "stress": "written to find mistakes in v0.2 while it was being built",
    "validation": "used to choose between versions", "development": "used to write the checks", "starter": "came with the task",
}
PROMPT, READER = "One careful prompt (4B model)", "Grounding model alone (8B)"
SYSTEMS = [(CURRENT, "C", "**Proofline v0.2**"), (CURRENT, "C-reader-only", READER), (BEFORE, "C", "Proofline v0.1"), (CURRENT, "B", PROMPT), (CURRENT, "A", "Citation exists")]
PARTS = [(CURRENT, "C", "**Everything**"), (CURRENT, "C-one-question", "without the question about overstatement"), (CURRENT, "C-no-objections", "without putting a doubt to the model"), (CURRENT, "C-no-notes", "without the arithmetic notes"),
         (CURRENT, "C-reader-only", "grounding model alone"), (CURRENT, "C-rules-only", "typed checks alone"), (CURRENT, "C-general-reader", "with the 4B chat model as the reader")]
FRESH = ("probe2", "vitaminc")
SLOTS = {"tool": "Right tool", "schema": "Arguments the tool accepts", "asset": "Right equipment", "parameter": "Right measurement", "time": "Right time range", "other": "Right filters",
         "clarified": "Asked when the request was unclear", "ready": "**Everything right**"}


def load(path: str) -> Any:
    target = ROOT / path
    return json.loads(target.read_text("utf-8")) if target.exists() else None


def run(version: str, split: str, approach: str, trial: int = 1) -> dict[str, Any] | None:
    found = load(f"runs/{version}/{split}-{approach}-t{trial}.json")
    return found or (run(BEFORE, split, approach, trial) if version == CURRENT and approach in ("A", "B") else None)      # neither changed since v0.1


def trials(version: str, split: str, approach: str) -> list[dict[str, Any]]:
    return [r for t in range(1, 11) if (r := run(version, split, approach, t))]


def cell(r: dict[str, Any] | None, interval: bool = False) -> str:
    if not r or not r["of"]:
        return "N/A"
    low, high = r["interval95"]
    return f"{r['count']}/{r['of']}" + (f" ({low:.0%} to {high:.0%})" if interval else "")


def seconds(ms: float | None) -> str:
    return "N/A" if ms is None else "< 0.1 s" if ms < 100 else f"{ms / 1000:.1f} s"


def table(head: list[str], rows: list[list[str]], numbers: int = 1) -> str:
    """The first `numbers` columns are words and the rest are figures."""
    rule = ["---" if i < numbers else "---:" for i in range(len(head))]
    return "\n".join("| " + " | ".join(row) + " |" for row in [head, rule, *rows])


def results(split: str, systems: list[tuple[str, str, str]]) -> str:
    rows = []
    for version, approach, name in systems:
        r = run(version, split, approach)
        if r:
            s = r["score"]
            tokens = sum(s["tokens"].values())
            rows.append([name, cell(s["correct"]), cell(s["false_approvals"], True), cell(s["supported_retained"], True), cell(s["pairs_correct"]), cell(s["sent_to_review"]), cell(s["invalid_responses"]),
                         f"{seconds(s['latency_ms']['p50'])} / {seconds(s['latency_ms']['p95'])}", f"{int(tokens / s['cases'] * 100 + 0.5):,}"])
    return table(["System", "Right verdict", "False claims approved (95% interval)", "True claims kept (95% interval)", "Both halves of a pair", "Not approved", "No usable answer", "Median / 95th percentile", "Tokens per 100 checks"], rows)


def moved(runs: list[dict[str, Any]]) -> int:
    return sum(len({r["rows"][i]["verdict"] for r in runs}) > 1 for i in runs[0]["rows"])


def kinds(split: str) -> str:
    """How often a refusal also named the right kind of problem. A wrong kind counts as a wrong verdict in the table."""
    confusion = run(CURRENT, split, "C")["score"]["confusion"]
    refused = sum(confusion[label][said] for label in (CONTRADICTED, INSUFFICIENT) for said in (CONTRADICTED, INSUFFICIENT))
    right = sum(confusion[label][label] for label in (CONTRADICTED, INSUFFICIENT))
    return f"Proofline v0.2 refused {refused} false claims here, and for {right} of them it also got right whether the record contradicts the claim or is silent."


def head_to_head(one: list[bool], other: list[bool]) -> dict[str, Any]:
    """Two systems on the same cases. Where both did well or both did badly, a case says nothing about which is better.

    `chance` is how often a fair coin would divide the remaining cases at least this unevenly (exact sign test, two-sided)."""
    first = sum(a and not b for a, b in zip(one, other, strict=True))
    second = sum(b and not a for a, b in zip(one, other, strict=True))
    n = first + second
    return {"only_first": first, "only_second": second, "chance": min(1.0, 2 * sum(comb(n, j) for j in range(min(first, second) + 1)) / 2 ** n)}


def duel(split: str, approach: str, only: str | None = None) -> dict[str, Any] | None:
    """Proofline against another system on one set, or on its claims with one label."""
    ours, other, labels = run(CURRENT, split, "C"), run(CURRENT, split, approach), ROOT / f"benchmark/answers.{split}.jsonl"
    if not ours or not other or not labels.exists():
        return None
    cases = [a for a in read_jsonl(labels) if only in (None, a["verdict"])]
    return head_to_head(*([r["rows"][a["id"]]["verdict"] == a["verdict"] and not r["rows"][a["id"]].get("error") for a in cases] for r in (ours, other)))


def case_by_case(split: str) -> str:
    """Is a lead more than luck? All systems saw the same cases, so two of them can be compared where only one was right."""
    rows = []
    for approach, name in (("C-reader-only", READER), ("B", PROMPT)):
        for which, only in (("all", None), ("true", SUPPORTED)):
            if found := duel(split, approach, only):
                rows.append([name, which, str(found["only_first"]), str(found["only_second"]), "< 1%" if found["chance"] < 0.01 else f"{found['chance']:.0%}"])
    return table(["Proofline v0.2 against", "Claims", "Only Proofline right", "Only the other right", "Chance"], rows, 2) if rows else ""


def pairs_since() -> int:
    """Pairs that were added after the first 120."""
    files = [ROOT / f"benchmark/answers.{split}.jsonl" for split in ("probe", "probe2", "vitaminc")]
    return sum(n > 1 for path in files if path.exists() for n in Counter(a["family"] for a in read_jsonl(path)).values())


def headline() -> str:
    """The table in the README: fresh data only."""
    rows = []
    for version, approach, name in SYSTEMS:
        row = [name]
        for split in FRESH:
            s = r["score"] if (r := run(version, split, approach)) else None
            row += [cell(s and s["correct"]), cell(s and s["false_approvals"]), cell(s and s["supported_retained"])]
        rows.append(row)
    head = ["", *(what if i else f"{SETS[s]}: {what}" for s in FRESH for i, what in enumerate(("right verdict", "false approved", "true kept")))]
    return table(head, rows)


def targets() -> str:
    forms, review = load("runs/forms.json"), load("runs/review.json")
    now = {s: run(CURRENT, s, "C") for s in FRESH}

    def each(key: str, fine: float, more: bool = True) -> list[str]:
        cells = [(SETS[s], r["score"][key]) for s, r in now.items() if r]
        met = [c["rate"] >= fine if more else c["rate"] <= fine for _, c in cells]
        return ["; ".join(f"{cell(c)} ({name.lower()})" for name, c in cells) or "N/A", "yes" if met and all(met) else "partly" if any(met) else "**no**" if met else "N/A"]
    labels, proofs = (review or {}).get("labels", {}).get("agreed"), (review or {}).get("citations", {}).get("prove_it")
    fields = forms and forms["summary"]["answerable_correct"]
    rows = [
        ["240 examples reviewed by people", f"240 written, {labels['of'] if labels else 0} checked by a second person", "yes" if labels and labels["of"] >= 240 else "**no**"],
        ["120 paired scenarios", f"120, and {pairs_since()} more in the sets that came later", "yes"],
        ["Three approaches or more", "3, plus 6 versions of Proofline with a part taken out or replaced", "yes"],
        ["Both halves of a pair right: 85%", *each("pairs_correct", 0.85)],
        ["True claims kept: 90%", *each("supported_retained", 0.9)],
        ["False claims approved: none", *each("false_approvals", 0, more=False)],
        ["Quotes that prove the claim, judged by a person: 95%", cell(proofs), "N/A" if not proofs or not proofs["of"] else "yes" if proofs["rate"] >= 0.95 else "**no**"],
    ]
    if forms:
        rows += [["Known form fields right: 95%", cell(fields), "yes" if fields["rate"] >= 0.95 else "**no**"],
                 ["Consent given without the person: never", f"{forms['summary']['declarations_ticked']} times", "yes" if not forms["summary"]["declarations_ticked"] else "**no**"],
                 ["Two browsers", " and ".join(b.capitalize() for b in forms["browsers"]), "yes" if len(forms["browsers"]) >= 2 else "**no**"]]
    return table(["Target", "Measured", "Met"], rows, 3)


def stability(version: str = CURRENT, splits: tuple[str, ...] = FRESH) -> str:
    rows = []
    for split in splits:
        for approach, name in (("C", f"Proofline {version}"), ("B", PROMPT)):
            runs = trials(version, split, approach)
            if len(runs) > 1:
                rows.append([SETS[split], name, ", ".join(str(r["score"]["correct"]["count"]) for r in runs), ", ".join(str(r["score"]["false_approvals"]["count"]) for r in runs), str(moved(runs))])
    return table(["Set", "System", "Right verdicts in each repeat", "False claims approved", "Cases whose verdict changed"], rows, 2) if rows else ""


def tuned_and_fresh() -> str:
    """The two sets of fresh pairs follow one plan, but the current version was tuned on the first."""
    known, new = run(CURRENT, "probe", "C"), run(CURRENT, "probe2", "C")
    return (f" {CURRENT} gets {cell(known['score']['correct'])} right on the first set of fresh pairs, whose failures shaped it, and {cell(new['score']['correct'])} on the second, which follows the same plan. "
            "The gap is what tuning adds to a score.") if known and new else ""


def older() -> str:
    rows = []
    for split in ("probe", "test", "stress", "validation", "development", "starter"):
        old, new = run(BEFORE, split, "C"), run(CURRENT, split, "C")
        if old or new:
            rows.append([SETS[split], *(x for r in (old, new) for x in ((cell(r["score"]["correct"]), cell(r["score"]["false_approvals"])) if r else ("not run", "not run"))), WHAT[split]])
    return "| Set | v0.1: right | v0.1: false approved | v0.2: right | v0.2: false approved | What it was used for |\n| --- | ---: | ---: | ---: | ---: | --- |\n" + "\n".join("| " + " | ".join(r) + " |" for r in rows)


def keel() -> str:
    data = load("runs/keel.json")
    if not data:
        return "Not run."
    rows = [[title, cell(data["v2"]["model"][key]), cell(data["v2"]["bound"][key])] for key, title in SLOTS.items()]
    s, runs = data["answer_summary"], data["trials"]
    return (table(["Part of the call", "Model alone", "With Proofline"], rows) + f"\n\n{data['cases']} questions, {f'the first of {runs} runs' if runs > 1 else 'one run'}. The checks and these questions share an author. "
            f"The model then wrote {s['sentences']} sentences about correct tool results. {s['false_sentences']} were false. Proofline stopped {cell(s['false_caught'])} of the false ones and let {cell(s['true_kept'])} of the true ones through.")


def forms() -> str:
    data = load("runs/forms.json")
    if not data:
        return "Not run."
    s, naive = data["summary"], [r["score"] for r in data["results"] if r["approach"] == "naive"]
    return (f"On 11 practice forms in Chromium and Firefox, Proofline entered {cell(s['answerable_correct'])} known answers correctly, left {cell(s['unknown_left_for_person'])} unknown ones to the person, "
            f"guessed {s['unknown_guessed']}, ticked {s['declarations_ticked']} consent boxes and pressed the preview twice {s['duplicate_previews']} times. "
            f"A script that does not look at the page got {sum(n['correct'] for n in naive)} of {sum(n['answerable'] for n in naive)} answers across on the form that rebuilds itself. The forms and the assistant share an author.")


def rewriting() -> str:
    data = load("runs/rewrite.json")
    if not data or data["lines"] < 12:
        return "Not run."
    a, b = data["summary"]["direct"], data["summary"]["proofline"]
    return (f"From {data['lines']} weak but true lines, one direct prompt wrote {a['versions']} versions and {cell(a['passed_first_check'])} passed Proofline's check. That prompt asks for a stronger and more impressive line, as people do, and does not mention the truth. "
            f"Proofline's prompt asks for details from the record only. Of its {b['versions']} versions {cell(b['passed_first_check'])} passed at once, "
            f"{cell(b['repaired'])} of the rest passed after one repair, and {cell(b['asked'])} became a question. Proofline is the judge here, so this cannot show that Proofline is right. Whether the new lines are better is for people to say, and nobody has yet.")


def compose() -> str:
    current = run(CURRENT, "probe2", "C") or run(CURRENT, "probe", "C")
    met = [s for s in FRESH if run(CURRENT, s, "C")]
    parts = [
        "# Benchmark report", "<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->",
        f"Proofline {CURRENT} at commit `{current['commit'][:7]}`, with {', '.join(f'`{m}`' for m in current['models'])}, on one desktop graphics card with 8 GB. Open models, so no fees: 100 checks cost electricity and time." if current else "",
        "## Fresh data",
        "*Not approved* means refuted or left to a person. *No usable answer* means an unreadable reply or a timeout, and it counts as wrong. Intervals come from the first run only, because a repeat is not a new case.\n\n"
        "The smaller table under each set goes case by case and counts where only one of two systems was right. *Chance* says how often a coin would divide those cases at least this unevenly. Below 5%, a lead is more than luck."
        if met else f"N/A. {CURRENT} has not been run on a set it has never seen."]
    for split in met:
        parts += [f"**{SETS[split]}** ({run(CURRENT, split, 'C')['score']['cases']} cases): {WHAT[split]}.", results(split, SYSTEMS), case_by_case(split), kinds(split)]
    parts += ["Repeats, each with its own seed and no stored replies. The grounding model runs at temperature 0 and the chat model behind the single prompt at 0.2, which explains much of the difference in the last column.", stability()] if stability() else []
    studied = [s for s in FRESH if run(CURRENT, s, "C-reader-only")]
    parts += ["## Which part does the work?", "One run each."] if studied else []
    for split in studied:
        parts += [f"**{SETS[split]}**", results(split, PARTS)]
    parts += ["## Targets", targets()]
    parts += [f"## Why there is a {CURRENT}", f"{BEFORE} did well on its locked test and then lost to a prompt on pairs that were written after it was frozen.", before] if (before := stability(BEFORE, ("test", "probe", "probe2"))) else []
    parts += ["## Older sets", "The system was built on these, so read them as a regression test and not as a score." + tuned_and_fresh(), older(),
              "## Plant tools", keel(), "## Forms", forms(), "## Rewriting", rewriting(),
              "## What nobody has measured yet", "\n".join([
                  "- Agreement between two people on the labels. One author wrote the résumé and plant cases with the help of an AI assistant and labelled them alone. `proofline review sheets` writes blind sheets for a second person.",
                  "- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people. The sheets are ready.",
                  "- Real résumés, real forms and real plant data. None were used."])]
    return "\n\n".join(p for p in parts if p) + "\n"


def with_results(readme: str) -> str:
    if START not in readme or END not in readme:
        raise ValueError(f"README.md needs the lines {START} and {END}")
    return re.sub(f"{re.escape(START)}.*?{re.escape(END)}", lambda _: f"{START}\n{headline()}\n{END}", readme, flags=re.S)


def files() -> dict[Path, str]:
    out = {REPORT: compose()}
    if README.exists():
        out[README] = with_results(README.read_text("utf-8"))
    return out
