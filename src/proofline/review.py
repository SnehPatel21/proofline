"""Sheets for people. What a machine should not grade about itself goes out blind and comes back as counts.

    proofline review sheets    write review/labels.csv, review/citations.csv and review/rewrites.csv
    proofline review score     read the filled sheets into runs/review.json

- labels: cases without their labels. Does a second person agree with the first?
- citations: every approval with the sentence it rests on. Does that sentence really prove the claim?
- rewrites: two versions of one line, in an order the reader cannot guess. Which would they rather use?

Until somebody fills them in, the report says N/A.
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path
from typing import Any

from .model import LABELS, SUPPORTED
from .runner import ROOT, load_answers, paths, read_jsonl
from .stats import rate

FOLDER = ROOT / "review"
LABELLED_BY_ONE = ("development", "validation", "test", "probe", "probe2", "probe3", "aimed", "stress", "brief", "long")
PER_SPLIT = 10
CITED_IN = ("probe3", "test")
COLUMNS = {
    "labels": ["id", "claim", "cited", "record", "verdict (supported / contradicted / insufficient)", "note"],
    "citations": ["id", "claim", "quoted passage", "does it prove the claim? (yes / partly / no)", "note"],
    "rewrites": ["id", "original", "notes", "version 1", "version 2", "more useful (1 / 2 / same)", "says more than the notes (1 / 2 / both / none)", "note"],
}


def _order(*parts: str) -> str:
    return hashlib.sha256("|".join(("review", *parts)).encode()).hexdigest()


def text(proposal: Any) -> str:
    return proposal if isinstance(proposal, str) else f"{proposal['tool']}({', '.join(f'{k}: {v}' for k, v in proposal['args'].items())})"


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
        out += [[c["id"], text(c["proposal"]), ", ".join(c["citations"]) or "nothing", "\n".join(f"[{k}] {v}" for k, v in c["evidence"].items()), "", ""] for c in picked[:PER_SPLIT]]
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


def swapped(key: str) -> bool:
    """Whether Proofline's version is shown second. Worked out from the row's ID, so the sheet itself does not give it away."""
    return int(_order("side", key), 16) % 2 == 1


def rewrite_rows(result: dict[str, Any]) -> list[list[str]]:
    out, ours = [], {r["id"]: r for r in result["rows"]["proofline"]}
    for theirs in result["rows"]["direct"]:
        mine = ours[theirs["id"]]
        for i, (a, b) in enumerate(zip(mine["versions"], theirs["versions"], strict=False), 1):
            if a["status"] == "ask" and mine["original_decision"]["verdict"] != SUPPORTED:
                continue        # the applicant saw a question here, and a question can't be compared with a line
            key = f"{theirs['id']}/{i}"
            pair = [a["text"] if a["status"] != "ask" else mine["original"], b["text"]]
            notes = "\n".join(f"[{k}] {v}" for k, v in theirs["evidence"].items())
            out.append([key, theirs["original"], notes, *(reversed(pair) if swapped(key) else pair), "", "", ""])
    return sorted(out, key=lambda row: _order("shuffle", row[0]))


def write(name: str, rows: list[list[str]], folder: Path = FOLDER) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{name}.csv"
    with target.open("w", encoding="utf-8-sig", newline="") as sheet:      # the mark at the start makes Excel read it as UTF-8
        csv.writer(sheet).writerows([COLUMNS[name], *rows])
    return target


def read(name: str, folder: Path = FOLDER) -> list[list[str]]:
    target = folder / f"{name}.csv"
    if not target.exists():
        return []
    with target.open(encoding="utf-8-sig", newline="") as sheet:
        return [row for row in csv.reader(sheet)][1:]


def _filled(rows: list[list[str]], column: int, allowed: tuple[str, ...], name: str) -> dict[str, str]:
    out = {}
    for row in rows:
        said = row[column].strip().lower()
        if said and said not in allowed:
            raise ValueError(f"{name}, {row[0]}: {row[column]!r} is not one of {', '.join(allowed)}")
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


def score(folder: Path = FOLDER) -> dict[str, Any]:
    truth = {a["id"]: a["verdict"] for split in LABELLED_BY_ONE if paths(split)[1].exists() for a in load_answers(split)}
    labels = _filled(read("labels", folder), 4, LABELS, "labels")
    pairs = [(truth[i], said) for i, said in labels.items() if i in truth]
    proofs = _filled(read("citations", folder), 3, ("yes", "partly", "no"), "citations")
    rows = read("rewrites", folder)
    better = _filled(rows, 5, ("1", "2", "same"), "rewrites")
    too_much = _filled(rows, 6, ("1", "2", "both", "none"), "rewrites")

    def side(key: str) -> str:
        return "2" if swapped(key) else "1"
    return {
        "labels": {"agreed": rate(sum(a == b for a, b in pairs), len(pairs)), "kappa": kappa(pairs), "disagreements": sorted(i for i, said in labels.items() if truth.get(i) != said)},
        "citations": {"prove_it": rate(sum(v == "yes" for v in proofs.values()), len(proofs)), "not_proof": sorted(i for i, v in proofs.items() if v != "yes")},
        "rewrites": {"proofline_preferred": rate(sum(v == side(k) for k, v in better.items()), len(better)), "no_difference": sum(v == "same" for v in better.values()),
                     "proofline_says_too_much": rate(sum(v in ("both", side(k)) for k, v in too_much.items()), len(too_much)),
                     "direct_says_too_much": rate(sum(v == "both" or v in ("1", "2") and v != side(k) for k, v in too_much.items()), len(too_much))},
    }
