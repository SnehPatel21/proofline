"""Sheets for people. What a machine should not grade about itself goes out blind and comes back as counts.

    proofline review sheets    write the empty sheets into review/
    proofline review score     read every filled copy into runs/review.json

- labels: cases without their labels. Does another person give them the same ones?
- citations: every approval with the sentence it rests on. Does that sentence really prove the claim?
- drafts: new versions of résumé lines from every way of writing them that was tried. The sheet does not say which came from where.

A reader saves a copy as review/filled/<sheet>.<name>.csv and fills in that one, so any number of people can read the same
sheet without seeing each other's answers. A name that begins with "ai-" is a machine. It is counted apart and never as a person.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
from itertools import combinations
from pathlib import Path
from typing import Any

from .model import LABELS, SUPPORTED
from .rewrite_eval import CONDITIONS, shown_in
from .runner import ROOT, load_answers, paths, read_jsonl
from .stats import rate

FOLDER = ROOT / "review"
LABELLED_BY_ONE = ("development", "validation", "test", "probe", "probe2", "probe3", "probe4", "aimed", "stress", "brief", "long")
PER_SPLIT = 10
CITED_IN = ("probe4", "test")
SCORES = ("1", "2", "3", "4", "5")
COLUMNS = {
    "labels": ["id", "claim", "cited", "record", "verdict (supported / contradicted / insufficient)", "note"],
    "citations": ["id", "claim", "quoted passage", "does it prove the claim? (yes / partly / no)", "note"],
    "drafts": ["id", "line before", "notes (a job description says what somebody wants, not what the applicant did)", "new line", "do the notes back every statement? (yes / no)", "what they do not back",
               "reads well (1 to 5)", "says something specific (1 to 5)", "would you send it? (1 to 5)", "note"],
}
TO_FILL = {"labels": 4, "citations": 3, "drafts": 4}       # the first column that the reader fills in


def _order(*parts: str) -> str:
    return hashlib.sha256("|".join(("review", *parts)).encode()).hexdigest()


def text(proposal: Any) -> str:
    return proposal if isinstance(proposal, str) else f"{proposal['tool']}({', '.join(f'{k}: {v}' for k, v in proposal['args'].items())})"


def notes(evidence: dict[str, str]) -> str:
    return "\n".join(f"[{k}] {v}" for k, v in evidence.items())


# --- writing ------------------------------------------------------------------------------------------------------------

def label_rows() -> list[list[str]]:
    """Ten cases from each set, picked by hash and only one from each pair, because its other half would give it away."""
    out = []
    for split in LABELLED_BY_ONE:
        if not paths(split)[0].exists():
            continue
        family = {a["id"]: a["family"] for a in load_answers(split)}
        seen: set[str] = set()
        picked = []
        for case in sorted(read_jsonl(paths(split)[0]), key=lambda c: _order("labels", c["id"])):
            if family[case["id"]] not in seen:
                seen.add(family[case["id"]])
                picked.append(case)
        out += [[c["id"], text(c["proposal"]), ", ".join(c["citations"]) or "nothing", notes(c["evidence"]), "", ""] for c in picked[:PER_SPLIT]]
    return sorted(out, key=lambda row: _order("shuffle", row[0]))


def citation_rows(runs: dict[str, dict[str, Any]]) -> list[list[str]]:
    out = []
    for split, run in runs.items():
        claims = {c["id"]: text(c["proposal"]) for c in read_jsonl(paths(split)[0])}
        for case_id, row in run["rows"].items():
            quotes = list(dict.fromkeys(f"[{q['source']}] {q['text']}" for c in row["claims"] if c["verdict"] == SUPPORTED for q in c["quotes"]))
            if row["verdict"] == SUPPORTED and quotes:
                out.append([case_id, claims[case_id], "\n".join(quotes), "", ""])
    return sorted(out, key=lambda row: _order("shuffle", row[0]))


def draft_rows(result: dict[str, Any]) -> list[list[str]]:
    """Every draft that some applicant would get to see. Those of one line stand together, so its notes have to be read only once."""
    out = [(_order("line", row["id"]), _order("draft", d["id"]), [d["id"], row["line"], notes(row["evidence"]), d["text"], *[""] * 6]) for row in result["rows"] for d in row["drafts"] if shown_in(d)]
    return [cells for *_, cells in sorted(out)]


def write(name: str, rows: list[list[str]], folder: Path = FOLDER) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as sheet:      # the mark at the start makes Excel read it as UTF-8
        csv.writer(sheet).writerows([COLUMNS[name.split(".")[0]], *rows])
    return target


# --- reading ------------------------------------------------------------------------------------------------------------

def read(target: Path) -> list[list[str]]:
    if not target.exists():
        return []
    with target.open(encoding="utf-8-sig", newline="") as sheet:
        return [row for row in csv.reader(sheet)][1:]


def filled_in(name: str, folder: Path = FOLDER) -> bool:
    """Has somebody written into the empty sheet itself?"""
    return any(cell.strip() for row in read(folder / f"{name}.csv") for cell in row[TO_FILL[name]:])


def copies(name: str, folder: Path = FOLDER) -> dict[str, list[list[str]]]:
    """The filled copies of one sheet, by reader."""
    return {path.stem.split(".", 1)[1]: read(path) for path in sorted((folder / "filled").glob(f"{name}.*.csv"))}


def is_person(reader: str) -> bool:
    return not reader.startswith("ai-")


def _answers(rows: list[list[str]], column: int, allowed: tuple[str, ...], where: str) -> dict[str, str]:
    out = {}
    for row in rows:
        said = row[column].strip().lower()
        if said and said not in allowed:
            raise ValueError(f"{where}, {row[0]}: {row[column]!r} is not one of {', '.join(allowed)}")
        if said:
            out[row[0]] = said
    return out


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    """Cohen's kappa: agreement beyond what two people would reach by guessing at the same rates."""
    if not pairs:
        return None
    observed, first, second = sum(a == b for a, b in pairs) / len(pairs), Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    chance = sum(first[k] * second[k] for k in first) / len(pairs) ** 2
    return None if chance == 1 else round((observed - chance) / (1 - chance), 3)


def between(said: dict[str, dict[str, str]]) -> dict[str, Any]:
    """How far every two readers agree on what both of them read."""
    out = {}
    for one, other in combinations(said, 2):
        pairs = [(said[one][i], said[other][i]) for i in said[one].keys() & said[other].keys()]
        out[f"{one} and {other}"] = {"agreed": rate(sum(a == b for a, b in pairs), len(pairs)), "kappa": kappa(pairs)}
    return out


def score_labels(folder: Path = FOLDER) -> dict[str, Any]:
    truth = {a["id"]: a["verdict"] for split in LABELLED_BY_ONE if paths(split)[1].exists() for a in load_answers(split)}
    said = {reader: {i: v for i, v in _answers(rows, 4, LABELS, f"labels by {reader}").items() if i in truth} for reader, rows in copies("labels", folder).items()}
    readers = {}
    for reader, labels in said.items():
        pairs = [(truth[i], v) for i, v in labels.items()]
        readers[reader] = {"person": is_person(reader), "agreed": rate(sum(a == b for a, b in pairs), len(pairs)), "kappa": kappa(pairs), "disagreements": sorted(i for i, v in labels.items() if truth[i] != v)}
    return {"checked_by_people": len({i for reader, labels in said.items() if is_person(reader) for i in labels}), "readers": readers, "between_readers": between(said)}


def score_citations(folder: Path = FOLDER) -> dict[str, Any]:
    said = {reader: _answers(rows, 3, ("yes", "partly", "no"), f"citations by {reader}") for reader, rows in copies("citations", folder).items()}
    return {"readers": {reader: {"person": is_person(reader), "prove_it": rate(sum(v == "yes" for v in proofs.values()), len(proofs)), "not_proof": sorted(i for i, v in proofs.items() if v != "yes")}
                        for reader, proofs in said.items()}, "between_readers": between(said)}


def score_drafts(result: dict[str, Any], folder: Path = FOLDER) -> dict[str, Any]:
    """What each reader made of the drafts, put back to where they came from. For a condition only the drafts count that it would show."""
    conditions = {d["id"]: shown_in(d) for row in result["rows"] for d in row["drafts"]}
    served = {name: {row["id"]: [d["id"] for d in row["drafts"] if name in conditions[d["id"]]] for row in result["rows"]} for name in CONDITIONS}
    said, readers = {}, {}
    for reader, rows in copies("drafts", folder).items():
        backed = said[reader] = {i: v for i, v in _answers(rows, 4, ("yes", "no"), f"drafts by {reader}").items() if i in conditions}
        marks = {what: _answers(rows, column, SCORES, f"drafts by {reader}") for what, column in (("reads_well", 6), ("specific", 7), ("would_send", 8))}
        by_condition = {}
        for name in CONDITIONS:
            mine = [i for i in backed if name in conditions[i]]
            entry: dict[str, Any] = {"backed": rate(sum(backed[i] == "yes" for i in mine), len(mine))}
            # A filter that lets nothing false through by letting nothing through is no help. So this counts lines too.
            entry["lines_with_a_backed_draft"] = rate(sum(any(backed.get(i) == "yes" for i in ids) for ids in served[name].values()), len(served[name])) if mine else rate(0, 0)
            for what, given in marks.items():
                values = [int(given[i]) for i in mine if i in given]
                entry[what] = round(sum(values) / len(values), 2) if values else None
            by_condition[name] = entry
        readers[reader] = {"person": is_person(reader), "read": len(backed), "by_condition": by_condition}
    return {"readers": readers, "between_readers": between(said)}


def score(rewriting: dict[str, Any] | None = None, folder: Path = FOLDER) -> dict[str, Any]:
    return {"labels": score_labels(folder), "citations": score_citations(folder), "drafts": score_drafts(rewriting, folder) if rewriting else {"readers": {}, "between_readers": {}}}
