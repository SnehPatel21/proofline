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

from . import rewrite_eval, sealed
from .forms import outside
from .model import CONTRADICTED, INSUFFICIENT, SUPPORTED
from .runner import ROOT, load_answers, paths, read_jsonl
from .stats import score

REPORT, README = ROOT / "docs/REPORT.md", ROOT / "README.md"
START, END = "<!-- results: written by `proofline report` -->", "<!-- /results -->"
VERSIONS = CURRENT, BEFORE, *_ = ("v0.4", "v0.3", "v0.2", "v0.1")
SETS = {
    "probe4": "Fresh pairs, fourth set", "vitaminc3": "Claims by other people, third sample", "ragtruth": "Sentences by AI, marked by people",
    "probe3": "Fresh pairs, third set", "vitaminc2": "Claims by other people, second sample", "probe2": "Fresh pairs, second set", "vitaminc": "Claims by other people, first sample", "probe": "Fresh pairs, first set",
    "aimed": "Aimed at what v0.3 changed", "test": "Locked test", "long": "Long lines", "brief": "Joined facts", "stress": "Hard single lines", "validation": "Validation", "development": "Development", "starter": "Starter cases",
    "ragtruth-dev": "Sentences by AI, to develop with", "vitaminc-dev": "Claims by other people, to develop with",
}
WHAT = {
    "probe4": "written and labelled after v0.4 was frozen, before any system saw it",
    "vitaminc3": "the next random sample of VitaminC, drawn after v0.4 was frozen: Wikipedia claims that other people wrote and labelled",
    "ragtruth": "a random sample of RAGTruth, drawn after v0.4 was frozen. Language models answered questions, described restaurants and summed up news from a given source, and annotators marked what the source does not carry",
    "probe3": "fresh for v0.3. Its failures were read before v0.4 was written, so for v0.4 it is development data",
    "vitaminc2": "fresh for v0.3, and development data since then",
    "probe2": "fresh for v0.2. Its failures shaped v0.3",
    "vitaminc": "fresh for v0.2. Two of its mistakes led to a change in v0.3",
    "probe": "fresh for v0.1. Its failures shaped v0.2",
    "aimed": "only joined facts, long lines, who did it, limits, and products with their kind. Written after v0.3 was frozen, to see whether its changes work on new lines",
    "test": "opened once for each version, so only the first look was fresh",
    "long": "several claims in one line, one of them wrong. v0.3 was built with it",
    "brief": "the examples from the task and more like them: does a product establish its kind, and do two facts belong together? v0.3 was built with it",
    "stress": "written to find mistakes in v0.2 while it was being built",
    "validation": "used to choose between versions", "development": "used to write the checks", "starter": "came with the task",
    "ragtruth-dev": "48 sentences from the training half of RAGTruth, read one by one while v0.4 was built", "vitaminc-dev": "60 edits from the development file of VitaminC",
}
PROMPT, READER = "One careful prompt (4B model)", "Grounding model alone (8B)"
SYSTEMS = [(CURRENT, "C", f"**Proofline {CURRENT}**"), (BEFORE, "C", f"Proofline {BEFORE}"), (CURRENT, "C-reader-only", READER), (CURRENT, "B", PROMPT), (CURRENT, "A", "Citation exists")]
PARTS = [(CURRENT, "C", "**Everything**"), (CURRENT, "C-in-full", "with every question asked in full"), (CURRENT, "C-one-question", "without the question about overstatement"), (CURRENT, "C-no-objections", "without putting a doubt to the model"),
         (CURRENT, "C-no-notes", "without the arithmetic notes"), (CURRENT, "C-whole-line", "without reading its claims one by one"),
         (CURRENT, "C-reader-only", "grounding model alone"), (CURRENT, "C-brief-reader", "grounding model alone, asked for a score without reasons"), (CURRENT, "C-rules-only", "typed checks alone")]
COSTS = [(CURRENT, "C", f"**Proofline {CURRENT}**"), (CURRENT, "C-in-full", f"{CURRENT}, every question asked in full"), (BEFORE, "C", f"Proofline {BEFORE}"), (CURRENT, "C-reader-only", READER),
         (CURRENT, "C-brief-reader", "Grounding model, a score without reasons"), (CURRENT, "B", PROMPT)]
FRESH = ("probe4", "vitaminc3", "ragtruth")
BY_OTHERS = ("vitaminc3", "ragtruth")       # nobody who works on Proofline wrote or labelled these
FOLLOW_UPS = ("overstatement", "doubts", "each")
FASTER = 0.4        # what v0.4 was asked for: 40% off the 95th percentile
NEW_TO = (("v0.1", "test"), ("v0.1", "probe"), ("v0.2", "probe2"), ("v0.3", "probe3"), ("v0.4", "probe4"))       # each version and the pairs it had never seen
SLOTS = {"tool": "Right tool", "schema": "Arguments the tool accepts", "asset": "Right equipment", "parameter": "Right measurement", "time": "Right time range", "other": "Right filters",
         "clarified": "Asked when the request was unclear, and about the right thing", "ready": "**Everything right**", "needless_questions": "Asked although the request was clear"}


def load(path: str) -> Any:
    target = ROOT / path
    return json.loads(target.read_text("utf-8")) if target.exists() else None


def run(version: str, split: str, approach: str, trial: int = 1) -> dict[str, Any] | None:
    older = VERSIONS[VERSIONS.index(version):] if approach in ("A", "B") else (version,)      # neither has changed since the first version, so an older run will do
    return next((found for v in older if (found := load(f"runs/{v}/{split}-{approach}-t{trial}.json"))), None)


def trials(version: str, split: str, approach: str) -> list[dict[str, Any]]:
    return [r for t in range(1, 11) if (r := run(version, split, approach, t))]


def pooled(version: str, approach: str, splits: tuple[str, ...] = FRESH) -> dict[str, Any] | None:
    """The first runs on several sets, scored as one."""
    runs = [run(version, split, approach) for split in splits]
    if not all(runs) or not all(paths(split, ROOT)[1].exists() for split in splits):
        return None
    return score([a for split in splits for a in load_answers(split, ROOT)], {i: row for r in runs for i, row in r["rows"].items()})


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


def per_hundred(s: dict[str, Any], *kinds: str) -> str:
    return f"{int(sum(s['tokens'][k] for k in kinds or s['tokens']) / s['cases'] * 100 + 0.5):,}"


def results(split: str, systems: list[tuple[str, str, str]]) -> str:
    rows = []
    for version, approach, name in systems:
        if r := run(version, split, approach):
            s = r["score"]
            rows.append([name, cell(s["correct"]), cell(s["false_approvals"], True), cell(s["supported_retained"], True), cell(s["pairs_correct"]), cell(s["sent_to_review"]), cell(s["invalid_responses"]),
                         f"{seconds(s['latency_ms']['p50'])} / {seconds(s['latency_ms']['p95'])}", per_hundred(s)])
    return table(["System", "Right verdict", "False claims approved (95% interval)", "True claims kept (95% interval)", "Both halves of a pair", "Not approved", "No usable answer", "Median / 95th percentile", "Tokens per 100 checks"], rows)


def costs() -> str:
    """What each way of checking gets right on the fresh sets together, and what it takes."""
    rows = []
    for version, approach, name in COSTS:
        if s := pooled(version, approach):
            rows.append([name, cell(s["correct"]), cell(s["false_approvals"]), cell(s["supported_retained"]), seconds(s["latency_ms"]["p50"]), seconds(s["latency_ms"]["p95"]), per_hundred(s, "prompt"), per_hundred(s, "completion")])
    return table(["All fresh sets together", "Right verdict", "False claims approved", "True claims kept", "Median", "95th percentile", "Tokens read per 100 checks", "Tokens written"], rows) if rows else ""


def saved(splits: tuple[str, ...] = FRESH) -> float | None:
    """The share of the 95th percentile that this version takes off the last one."""
    now, then = pooled(CURRENT, "C", splits), pooled(BEFORE, "C", splits)
    return 1 - now["latency_ms"]["p95"] / then["latency_ms"]["p95"] if now and then else None


def small(name: str) -> str:
    """The name of a set inside a sentence. "AI" keeps its capitals."""
    return name[0].lower() + name[1:]


def asked_again(split: str) -> str:
    """How many claims needed a second question. Only those can be checked faster than before."""
    rows = run(CURRENT, split, "C")["rows"].values()
    return f"{sum(any(step['stage'] in FOLLOW_UPS for step in row.get('trace', [])) for row in rows)} of {len(rows)} ({small(SETS[split])})"


def worth_it() -> str:
    now, then, less, pairs = pooled(CURRENT, "C"), pooled(BEFORE, "C"), saved(), saved(FRESH[:1])
    if less is None or pairs is None:
        return ""
    return (f"Against {BEFORE}, the slowest twentieth of the checks starts at {seconds(now['latency_ms']['p95'])} instead of {seconds(then['latency_ms']['p95'])}, which is {abs(less):.0%} {'less' if less >= 0 else 'more'}. "
            f"On the fresh pairs alone it is {abs(pairs):.0%} {'less' if pairs >= 0 else 'more'}. "
            f"{CURRENT} gets {cell(now['correct'])} right and approves {cell(now['false_approvals'])} false claims, and {BEFORE} {cell(then['correct'])} and {cell(then['false_approvals'])}.\n\n"
            f"{CURRENT} saves time on second questions only. It first asks for a score alone, and the model writes its reasons only when that score is not close to certain. "
            f"The number of claims that needed a second question was {', '.join(asked_again(s) for s in FRESH)}. Where few claims need one, there is little to save.")


def moved(runs: list[dict[str, Any]]) -> int:
    return sum(len({r["rows"][i]["verdict"] for r in runs}) > 1 for i in runs[0]["rows"])


def kinds(split: str) -> str:
    """How often a refusal also named the right kind of problem. A wrong kind counts as a wrong verdict in the table."""
    confusion = run(CURRENT, split, "C")["score"]["confusion"]
    refused = sum(confusion[label][said] for label in (CONTRADICTED, INSUFFICIENT) for said in (CONTRADICTED, INSUFFICIENT))
    right = sum(confusion[label][label] for label in (CONTRADICTED, INSUFFICIENT))
    return f"Proofline {CURRENT} refused {refused} false claims here, and for {right} of them it also got right whether the record contradicts the claim or is silent."


def head_to_head(one: list[bool], other: list[bool]) -> dict[str, Any]:
    """Two systems on the same cases. Where both did well or both did badly, a case says nothing about which is better.

    `chance` is how often a fair coin would divide the remaining cases at least this unevenly (exact sign test, two-sided)."""
    first = sum(a and not b for a, b in zip(one, other, strict=True))
    second = sum(b and not a for a, b in zip(one, other, strict=True))
    n = first + second
    return {"only_first": first, "only_second": second, "chance": min(1.0, 2 * sum(comb(n, j) for j in range(min(first, second) + 1)) / 2 ** n)}


def duel(split: str, against: tuple[str, str], only: str | None = None, version: str = CURRENT) -> dict[str, Any] | None:
    """One version of Proofline against another system, given as (version, approach), on one set or on its claims with one label."""
    ours, other, labels = run(version, split, "C"), run(against[0], split, against[1]), paths(split, ROOT)[1]
    if not ours or not other or not labels.exists():
        return None
    cases = [a for a in read_jsonl(labels) if only in (None, a["verdict"])]
    return head_to_head(*([r["rows"][a["id"]]["verdict"] == a["verdict"] and not r["rows"][a["id"]].get("error") for a in cases] for r in (ours, other)))


RIVALS = ((CURRENT, "C-reader-only", READER), (BEFORE, "C", f"Proofline {BEFORE}"), (CURRENT, "B", PROMPT))


def leads() -> str:
    """The short answer for the first page: against each rival, is the difference more than luck?"""
    rows = []
    for version, approach, name in RIVALS:
        found = [duel(split, (version, approach)) for split in FRESH]
        if any(found):
            rows.append([name, *("N/A" if not d else f"{d['only_first']} to {d['only_second']}, " + ("level" if d["only_first"] == d["only_second"] else "more than luck" if d["chance"] < 0.05 else "can be luck") for d in found)])
    return table([f"{CURRENT} against", *(SETS[s] for s in FRESH)], rows, 3) if rows else ""


def case_by_case(split: str) -> str:
    """Is a lead more than luck? All systems saw the same cases, so two of them can be compared where only one was right."""
    rows = []
    for version, approach, name in RIVALS:
        for which, only in (("all", None), ("true", SUPPORTED)):
            if found := duel(split, (version, approach), only):
                rows.append([name, which, str(found["only_first"]), str(found["only_second"]), "< 1%" if found["chance"] < 0.01 else f"{found['chance']:.0%}"])
    return table([f"Proofline {CURRENT} against", "Claims", "Only Proofline right", "Only the other right", "Chance"], rows, 2) if rows else ""


def pairs_since() -> int:
    """Pairs that were added after the first 120. One sentence from each source makes no pairs."""
    files = [paths(split, ROOT)[1] for split in SETS if split not in ("starter", "development", "validation", "test", "stress")]
    return sum(n > 1 for path in files if path.exists() for n in Counter(a["family"] for a in read_jsonl(path)).values())


def headline() -> str:
    """The table in the README: fresh data only."""
    rows = []
    for version, approach, name in SYSTEMS:
        row = [name]
        for split in FRESH:
            s = r["score"] if (r := run(version, split, approach)) else None
            row += [cell(s and s["correct"]), cell(s and s["false_approvals"])]
        rows.append([*row, seconds(s["latency_ms"]["p95"] if (s := pooled(version, approach)) else None)])
    return table(["", *(what if i else f"{SETS[s]}: {what}" for s in FRESH for i, what in enumerate(("right verdict", "false approved"))), "95% are done in"], rows)


def readers(what: str) -> dict[str, Any]:
    """The filled sheets of one kind, people only."""
    return {name: r for name, r in ((load("runs/review.json") or {}).get(what, {}).get("readers", {})).items() if r["person"]}


def each(key: str, fine: float, more: bool = True) -> list[str]:
    cells = [(SETS[s], r["score"][key]) for s in FRESH if (r := run(CURRENT, s, "C")) and r["score"][key]["of"]]
    met = [c["rate"] >= fine if more else c["rate"] <= fine for _, c in cells]
    return ["; ".join(f"{cell(c)} ({small(name)})" for name, c in cells) or "N/A", "yes" if met and all(met) else "partly" if any(met) else "**no**" if met else "N/A"]


def yes(met: bool) -> str:
    return "yes" if met else "**no**"


def targets() -> str:
    """What the task asked for."""
    forms, labelled = load("runs/forms.json"), (load("runs/review.json") or {}).get("labels", {}).get("checked_by_people", 0)
    proofs = min((r["prove_it"] for r in readers("citations").values() if r["prove_it"]["of"]), key=lambda c: c["rate"], default=None)
    rows = [
        ["240 examples reviewed by people", f"240 written, {labelled} checked by a second person", yes(labelled >= 240)],
        ["120 paired scenarios", f"120, and {pairs_since()} more in the sets that came later", "yes"],
        ["Three approaches or more", f"3, plus {len(PARTS) - 1} versions of Proofline with a part taken out or replaced", "yes"],
        ["Both halves of a pair right: 85%", *each("pairs_correct", 0.85)],
        ["True claims kept: 90%", *each("supported_retained", 0.9)],
        ["False claims approved: none", *each("false_approvals", 0, more=False)],
        ["Quotes that prove the claim, judged by a person: 95%", cell(proofs), yes(proofs["rate"] >= 0.95) if proofs else "N/A"],
    ]
    if forms:
        fields, s = forms["summary"]["answerable_correct"], forms["summary"]
        rows += [["Known form fields right: 95%", f"{cell(fields)} on our own forms", yes(fields["rate"] >= 0.95)],
                 ["Consent given without the person: never", f"{s['declarations_ticked']} times", yes(not s["declarations_ticked"])],
                 ["Two browsers", " and ".join(b.capitalize() for b in forms["browsers"]), yes(len(forms["browsers"]) >= 2)]]
    return table(["Target", "Measured", "Met"], rows, 3)


def review_asked() -> str:
    """What a reviewer of v0.3 asked of this version."""
    limits, scorers, strangers, now, then = load("runs/boundaries.json"), load("runs/planted.json"), load("runs/outside-2.json"), pooled(CURRENT, "C"), pooled(BEFORE, "C")
    rows = [["1,000 generated tests of numerical limits", f"{limits['right']:,} of {limits['pairs']:,} right" if limits else "N/A", yes(limits["right"] == limits["pairs"] >= 1000) if limits else "N/A"]]
    if scorers:
        planted, passed = (sum(scorers[what][key] for what in ("sentences", "calls and questions")) for key in ("planted", "passed"))
        rows.append(["The scorer catches wrong equipment, units, dates and questions", f"{passed} of {planted:,} planted mistakes got past it", yes(not passed)])
    labelled = (load("runs/review.json") or {}).get("labels", {}).get("checked_by_people", 0)
    others = sum(r["score"]["cases"] for s in BY_OTHERS if (r := run(CURRENT, s, "C")))
    rows += [["100 examples labelled by other people", f"{others} fresh claims, and none of them is a résumé line. Of our own cases, other people have labelled {labelled}", "partly" if others >= 100 > labelled else yes(labelled >= 100)],
             ["20 real résumés, with consent and without names", "0", "**no**"]]
    if strangers:
        s = strangers["summary"]
        rows.append(["10 unfamiliar forms by other people", f"{s['forms']}. Known fields entered: {cell(s['known_entered'])}. Entered wrongly: {s['known_wrong']}. Fields filled that the record does not cover: {s['unknown_guessed']} of {s['unknown_kept']['of']}", "yes"])
    if now and then:
        kept = now["correct"]["count"] >= then["correct"]["count"] and now["false_approvals"]["count"] <= then["false_approvals"]["count"]
        less = {"on the fresh pairs": saved(FRESH[:1]), "on all fresh sets together": saved()}      # v0.3 was slow on résumé lines, and the first set holds those
        met = [share >= FASTER for share in less.values()]
        rows.append([f"95th percentile down by {FASTER:.0%}, and no less reliable", ", ".join(f"{-share:+.0%} {where}".replace("-", "−") for where, share in less.items())
                     + f". Right: {cell(now['correct'])} after {cell(then['correct'])}. False claims approved: {cell(now['false_approvals'])} after {cell(then['false_approvals'])}", "**no**" if not kept or not any(met) else "yes" if all(met) else "partly"])
    rows.append(["A missing run, a changed label or an incomplete record blocks a release", "The gate compares every result with a list that was committed first", "yes"])
    return table(["Asked for", "Measured", "Met"], rows, 3)


def stability(versions: tuple[str, ...] = (CURRENT,), splits: tuple[str, ...] = FRESH) -> str:
    """Repeats side by side. The prompt is in the table of the current version for the fresh sets, and in the older one for the others."""
    rows = []
    for split in splits:
        for version, approach, name in [*((v, "C", f"Proofline {v}") for v in versions), *([(CURRENT, "B", PROMPT)] if CURRENT in versions or split not in FRESH else [])]:
            runs = trials(version, split, approach)
            if len(runs) > 1:
                rows.append([SETS[split], name, ", ".join(str(r["score"]["correct"]["count"]) for r in runs), ", ".join(str(r["score"]["false_approvals"]["count"]) for r in runs), str(moved(runs)),
                             ", ".join(seconds(r["score"]["latency_ms"]["p95"]) for r in runs)])
    return table(["Set", "System", "Right verdicts in each repeat", "False claims approved", "Cases whose verdict changed", "95th percentile in each"], rows, 2) if rows else ""


def tuned_and_fresh() -> str:
    """The sets of fresh pairs follow one plan, but the current version was tuned on the older ones."""
    known, new = run(CURRENT, "probe3", "C"), run(CURRENT, "probe4", "C")
    return (f" {CURRENT} gets {cell(known['score']['correct'])} right on the third set of fresh pairs, whose failures were known when it was written, and {cell(new['score']['correct'])} on the fourth, which follows the same plan."
            ) if known and new else ""


def older() -> str:
    rows, order = [], VERSIONS[::-1]
    for split in SETS:
        found = [run(version, split, "C") for version in order]
        if split not in FRESH and any(found):
            rows.append([SETS[split], WHAT[split], *(f"{cell(r['score']['correct'])}, {r['score']['false_approvals']['count']}" if r else "not run" for r in found)])
    return table(["Set", "What it was used for", *(f"{version}: right, false approved" for version in order)], rows, 2)


def no_lead() -> str:
    """v0.2 and v0.3 on the pairs that neither had seen."""
    then, now = run("v0.2", "probe3", "C"), run("v0.3", "probe3", "C")
    return (f" On the third set of fresh pairs, which neither had seen, v0.2 got {cell(then['score']['correct'])} right and approved {cell(then['score']['false_approvals'])} false claims, "
            f"and v0.3 got {cell(now['score']['correct'])} right and approved {cell(now['score']['false_approvals'])}.") if then and now else ""


def story() -> str:
    """Every version on the pairs that were new to it, next to the prompt it has to beat."""
    rows = []
    for version, split in NEW_TO:
        if ours := run(version, split, "C"):
            prompt = run(version, split, "B")
            rows.append([version, SETS[split], *(cell(ours["score"][key]) for key in ("correct", "false_approvals", "supported_retained", "pairs_correct")), cell(prompt and prompt["score"]["correct"])])
    return table(["Version", "Set that was new to it", "Right verdict", "False claims approved", "True claims kept", "Both halves of a pair", "Right verdict by one careful prompt"], rows, 2)


def keel() -> str:
    data = load("runs/keel.json")
    if not data:
        return "Not run."
    rows = [[title, *(cell(data["v2"][who].get(key)) for who in ("model", "bound"))] for key, title in SLOTS.items()]
    s, runs = data["answer_summary"], data["trials"]
    return (table(["Part of the call", "Model alone", "With Proofline"], rows) + f"\n\n{data['cases']} questions, {f'the first of {runs} runs' if runs > 1 else 'one run'}. The checks and these questions share an author. "
            f"The model then wrote {s['sentences']} sentences about correct tool results. {s['false_sentences']} were false. Proofline stopped {cell(s['false_caught'])} of the false ones and let {cell(s['true_kept'])} of the true ones through.")


def limits() -> str:
    data = load("runs/boundaries.json")
    if not data:
        return "Not run."
    return (f"“At least 2”, “more than 2”, “two to four” and “about 2” are sets of numbers. A claim follows from its source when every number that the source allows is one that the claim allows, and it is contradicted when none is. "
            f"{data['pairs']:,} generated pairs of such statements, on both sides of every point where the answer changes, compare the code with that definition worked out by counting: {data['right']:,} right, and {data['called_supported_wrongly']} wrongly called supported.")


def scorers() -> str:
    data = load("runs/planted.json")
    if not data:
        return "Not run."
    s, c = data["sentences"], data["calls and questions"]
    return (f"A scorer that lets mistakes pass makes every number above it worthless, so it is tested with mistakes of its own. {s['planted']:,} sentences and {c['planted']:,} calls and questions each hold one planted mistake: another boiler, unit, date, limit, or a question about the wrong thing. "
            f"{s['passed'] + c['passed']} got past the scorers. They accepted {s['right_accepted']} of {s['right']} right sentences and {c['right_accepted']} of {c['right']} right calls, and left {s['left_to_a_person']} sentences to a person. "
            "The scorers and the planted mistakes share an author.")


def forms() -> str:
    data = load("runs/forms.json")
    if not data:
        return "Not run."
    s, naive = data["summary"], [r["score"] for r in data["results"] if r["approach"] == "naive"]
    return (f"On {len({r['form'] for r in data['results']})} practice forms of our own in Chromium and Firefox, Proofline entered {cell(s['answerable_correct'])} known answers correctly, left {cell(s['unknown_left_for_person'])} unknown ones to the person, "
            f"guessed {s['unknown_guessed']}, ticked {s['declarations_ticked']} consent boxes and pressed the preview twice {s['duplicate_previews']} times. "
            f"A script that does not look at the page got {sum(n['correct'] for n in naive)} of {sum(n['answerable'] for n in naive)} answers across on the form that rebuilds itself. These forms and the assistant share an author.")


STRANGERS = (("outside-1", "First set, first meeting"), ("outside-1-again", "First set again, after its mistakes were read"), ("outside-2", f"**Second set, first meeting with {CURRENT}**"))


def strangers() -> str:
    """Forms that other people published. A field counts once however many browsers saw it, and the worse one decides."""
    rows = []
    for name, title in STRANGERS:
        if data := load(f"runs/{name}.json"):
            s = outside.summary(data["results"])
            rows.append([title, str(s["forms"]), cell(s["known_entered"], True), str(s["known_left"] + s["known_refused_by_page"]), str(s["known_wrong"]), f"{s['unknown_guessed']}/{s['unknown_kept']['of']}", str(s["boxes_ticked"]), str(s["sent"]), str(s["misreported"]), str(s["crashed"])])
    if not rows:
        return ""
    return ("Practice pages from public repositories, written by people who never heard of this project. The right answers were written down before the assistant saw a page, and the first meeting is the one that counts.\n\n"
            + table(["", "Forms", "Known answers entered (95% interval)", "Left to the person", "Entered wrongly", "Filled without a source", "Boxes ticked", "Sent", "Reported wrongly", "Crashed"], rows))


def judged(name: str) -> list[list[str]]:
    """What each reader of the blind sheet said about the drafts of one condition."""
    found = (load("runs/review.json") or {}).get("drafts", {}).get("readers", {})
    return [[rewrite_eval.CONDITIONS[name], who if r["person"] else f"{who} (a machine)", cell(c["backed"]), cell(c["lines_with_a_backed_draft"]), *(str(c[what] or "N/A") for what in ("reads_well", "specific", "would_send"))]
            for who, r in found.items() for c in [r["by_condition"][name]]]


def rewriting() -> str:
    data = load("runs/rewrite.json")
    if not data or "conditions" not in data:
        return "Not run."
    parts = ["Four ways to make a weak résumé line stronger, and the product itself. The last three start from the same drafts, so they differ only in what is taken away. The objections are Proofline's opinion and not the truth: "
             "it is the judge here, and whether a draft is true and worth using is for people to say."]
    named = {"lines-2": f"**New lines**, written after {CURRENT} was frozen", "lines": "**Older lines**, which v0.3 was measured with"}
    for kind, title in named.items():
        if rows := [r for r in data["rows"] if r.get("set") == kind]:
            s, before = rewrite_eval.summarise(rows), rewrite_eval.originals(rows)
            parts += [f"{title}. {len(rows)} lines. {before['overstated_stopped']['of']} of them say more than their notes, and Proofline stopped {cell(before['overstated_stopped'])}. The others are true and weak, and it recognised {cell(before['true_recognised'])}.",
                      table(["", "Drafts shown", "Lines that got one", "New details in each", "Typed checks object to", "The full check refuses", "Median wait for a line"],
                            [[title, str(s[name]["drafts"]), cell(s[name]["lines_served"]), str(s[name]["new_details_each"]), cell(s[name].get("typed_check_objects")), cell(s[name].get("full_check_refuses")), f"{s[name]['seconds']['p50']:.1f} s"] for name, title in data["conditions"].items()])]
            loop = s["loop"]
            sent_back = f"repaired {cell(loop['repaired'])} of the drafts it sent back" if loop["repaired"]["of"] else "sent no draft back"
            parts.append(f"The product {sent_back}, and it left {cell(loop['left_with_a_question'])} lines with a question to the applicant instead of a new version.")
    opinions = [row for name in rewrite_eval.CONDITIONS for row in judged(name)]
    parts += ["**What readers say who do not know where a draft came from**", table(["", "Reader", "Drafts backed by the notes", "Lines with a backed draft", "Reads well (1 to 5)", "Specific", "Would send it"], opinions, 2)] if opinions else [
        "Nobody has read the drafts yet. The blind sheet is `review/drafts.csv`."]
    return "\n\n".join(parts)


def by_readers() -> str:
    """Labels and quotes, read by somebody else."""
    data, rows = load("runs/review.json") or {}, []
    for what, title, key in (("labels", "Same label as ours", "agreed"), ("citations", "The quote proves the claim", "prove_it")):
        rows += [[title, who if r["person"] else f"{who} (a machine)", cell(r[key], True), str(r["kappa"]) if r.get("kappa") is not None else "N/A"] for who, r in data.get(what, {}).get("readers", {}).items()]
    return table(["Question", "Reader", "Yes (95% interval)", "Cohen's kappa"], rows, 2) if rows else "Nobody has filled in a sheet yet. `proofline review sheets` writes them, and `review/README.md` explains how."


def hidden() -> str:
    """Sets that somebody else wrote and sealed."""
    names, rows = [o["name"] for o in sealed.rows_of(ROOT / sealed.OPENINGS)], []
    for name in names:
        if data := load(f"runs/sealed/{name}.json"):
            for system, title in (("C", f"**Proofline {data['version']}**"), ("C-reader-only", READER), ("B", PROMPT), ("A", "Citation exists")):
                s = data["systems"][system]["score"]
                rows.append([name, data["seal"]["author"] or "not named", title, cell(s["correct"]), cell(s["false_approvals"], True), cell(s["supported_retained"], True)])
    waiting = [s["name"] for s in sealed.rows_of(ROOT / sealed.SEALS) if s["name"] not in names]
    return "\n\n".join(p for p in [
        "The hardest test is a set that somebody else wrote and that nobody here has seen. Its fingerprint is committed first, then it is run once, and everything is published.",
        table(["Set", "Author", "System", "Right verdict", "False claims approved (95% interval)", "True claims kept (95% interval)"], rows, 3) if rows else "Nobody has sent one yet. `proofline seal` checks a file and prints its fingerprint.",
        f"Sealed and not opened yet: {', '.join(waiting)}." if waiting else ""] if p)


def plant_in_short() -> str:
    data = load("runs/keel.json")
    return (f"On {data['cases']} questions to a plant logbook the model alone got {cell(data['v2']['model']['ready'])} calls right in every part, and with Proofline it got {cell(data['v2']['bound']['ready'])}. "
            "The checks and these questions share an author.") if data else ""


def compose() -> str:
    current = next((r for split in SETS if (r := run(CURRENT, split, "C"))), None)
    met = [s for s in FRESH if run(CURRENT, s, "C")]
    parts = [
        "# Benchmark report", "<!-- Written by `proofline report` from the run files. Do not edit it by hand. -->",
        f"Proofline {CURRENT} at commit `{current['commit'][:7]}`, with {', '.join(f'`{m}`' for m in current['models'])}, on one desktop graphics card with 8 GB. Open models, so no fees: 100 checks cost electricity and time." if current else "",
        "## The report on one page",
        *(["Proofline compares a claim or a tool call with the sources it cites. It says *supported*, *contradicted* or *not enough evidence*. "
           f"The sets in this table are fresh: they were written or drawn after {CURRENT} was frozen. The first is our own. Other people labelled the other two, which hold no résumé lines.",
           headline(), "All systems saw the same claims. The next table counts those that only one of two systems got right, and says whether chance alone could explain the difference.", leads(),
           "**Is it worth its time?**", costs(), worth_it()] if met else []),
        plant_in_short(),
        "**What a reviewer of the last version asked for**", review_asked(),
        "**What the task asked for**", targets(),
        "**What nobody has measured yet**", "\n".join([
            "- Whether another person gives our own cases the same labels. One author wrote them with the help of an AI assistant and labelled them alone.",
            "- Whether a quote really proves its claim, and whether a rewritten line is more useful. Both need people, and the blind sheets are ready.",
            "- Real résumés and real plant data. None were used. The strangers' forms are practice pages, not live job portals.",
            "- Whether the models had seen VitaminC or RAGTruth in their training. Both are public, and nobody can rule it out."]),
        "Everything below is detail.",
        "## Fresh data",
        "*Not approved* means refuted or left to a person. *No usable answer* means an unreadable reply or a timeout, and it counts as wrong. Intervals come from the first run only, because a repeat is not a new case.\n\n"
        "The smaller table under each set goes case by case and counts where only one of two systems was right. *Chance* says how often a coin would divide those cases at least this unevenly. Below 5%, a lead is more than luck."
        if met else f"N/A. {CURRENT} has not been run on a set it has never seen."]
    for split in met:
        parts += [f"**{SETS[split]}** ({run(CURRENT, split, 'C')['score']['cases']} cases): {WHAT[split]}.", results(split, SYSTEMS), case_by_case(split), kinds(split)]
        if split == "ragtruth":
            parts.append(by_kind(split))
    parts += ["Repeats, each with its own seed and no stored replies. The grounding model runs at temperature 0 and the chat model behind the single prompt at 0.2, which explains much of the difference in how many verdicts changed.", stability((CURRENT, BEFORE))] if stability() else []
    studied = [s for s in FRESH if run(CURRENT, s, "C-reader-only")]
    parts += ["## Which part does the work?", "One run each."] if studied else []
    for split in studied:
        parts += [f"**{SETS[split]}**", results(split, PARTS)]
    parts += ["## A set that nobody here has seen", hidden(), "## What readers say about our own labels and quotes", by_readers(), "## Numbers as limits", limits(), "## Can the scorers be fooled?", scorers()]
    parts += ["## Why there are four versions",
              "v0.1 did well on its locked test and then lost to a prompt on pairs that were written after it was frozen. In v0.2 nothing passes because its words match. It did better on the next fresh pairs, and then it failed on examples "
              "from the task itself: it did not know that OpenAI is an AI service, and it approved lines that join two facts which the record keeps apart. v0.3 looks at such links." + no_lead()
              + " It also took longer. v0.4 came out of a review by somebody else, who found limits that were compared wrongly, scorers that let mistakes pass, and a release gate that skipped what was missing.",
              story(), "Repeats of the older versions, and of the prompt on the older sets:", stability(VERSIONS[1:], ("probe3", "vitaminc2", "probe2", "probe", "test"))] if any(run(v, s, "C") for v, s in NEW_TO) else []
    parts += ["## Older sets", "The system was built on these, so read them as a regression test and not as a score." + tuned_and_fresh(), older(),
              "## Plant tools", keel(), "## Forms", forms(), strangers(), "## Rewriting", rewriting()]
    return "\n\n".join(p for p in parts if p) + "\n"


def by_kind(split: str) -> str:
    s = run(CURRENT, split, "C")["score"]
    return table(["Kind", "Right verdict"], [[kind[0].upper() + kind[1:], cell(c)] for kind, c in s["by_phenomenon"].items()])


def with_results(readme: str) -> str:
    if START not in readme or END not in readme:
        raise ValueError(f"README.md needs the lines {START} and {END}")
    return re.sub(f"{re.escape(START)}.*?{re.escape(END)}", lambda _: f"{START}\n{headline()}\n{END}", readme, flags=re.S)


def files() -> dict[Path, str]:
    out = {REPORT: compose()}
    if README.exists():
        out[README] = with_results(README.read_text("utf-8"))
    return out
