"""Draw a sample of sentences that language models wrote and people marked.

    python benchmark/ragtruth.py path/to/RAGTruth/dataset ragtruth        the sample that measures v0.4
    python benchmark/ragtruth.py path/to/RAGTruth/dataset ragtruth-dev    a sample to develop with

VitaminC has claims that people wrote. In RAGTruth the claims come from language models that answered questions, described a
restaurant and summed up news from a given source, and annotators marked every stretch that the source does not carry.

    Cheng Niu et al.: RAGTruth: A Hallucination Corpus for Developing Trustworthy Retrieval-Augmented Language Models, ACL 2024.
    https://github.com/ParticleMedia/RAGTruth, MIT licence

The corpus is free to use, and the news, web pages and reviews in it belong to others. So this repository holds no text of it:
the answer file names each response and the place of the sentence in it, and the cases are written to `.cache/ragtruth`,
which git ignores. Their fingerprint is in `external.json`, so whoever builds them again can see that they are the same.

The rule for the sample. A sentence stands for itself: six to sixty words, no pronoun among its first three words, and nothing
about "the passage" or "the article". One sentence for each source, because two of them would not be independent. From every task
the same number, half of them without a mark, a quarter with a marked conflict and a quarter with something the source does not
have, each time the first by a hash. Where there are fewer, all of them: answers to questions seldom conflict with their source,
and only seven such sentences meet the rule. A mark that the annotators called true all the same is no sign of a mistake, and neither
is one that comes from an empty field, so sentences with such a mark are left out. Nobody picks a case.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from external import record

from proofline.runner import paths
from proofline.text import sentences

FILES = {"response.jsonl": "e4c2e4ac24fff676d8984cc61c35d791612fadc58015335d97dd632375e18073", "source_info.jsonl": "0dffc26ea9f3c1c3d7c7e8336b56ef1646e3cec876edffcca3c9c624d12d578b"}
TASKS = {"QA": "an answer from web pages", "Data2txt": "a description from data", "Summary": "a summary of news"}
SAMPLES = {"ragtruth": ("test", 24, 12), "ragtruth-dev": ("train", 8, 4)}       # which half of RAGTruth; from each task so many sentences without a mark, and with each kind of mark
ABOUT_THE_TEXT = re.compile(r"\b(?:passages?|articles?|summar\w+|provided|given|based on|according to|mentions?|mentioned|context|json|data|information|sources?|here (?:is|are)|unable to|sorry|I|I'm|note)\b", re.I)
PRONOUN = re.compile(r"^(?:\W*[\w'’-]+){0,2}?\W*\b(?:it|they|he|she|this|these|those|that|its|their|his|her|them|him|there|here|you|your|we|our|both|another|others?|such)\b", re.I)


def digest(*parts: str) -> str:
    return hashlib.sha256("|".join(("proofline", "ragtruth", *parts)).encode()).hexdigest()


def lines(value: Any, name: str = "") -> list[str]:
    """Nested data as lines that a person can read: "hours, Monday: 17:0-21:0"."""
    if isinstance(value, dict):
        return [line for key, inner in value.items() for line in lines(inner, f"{name}, {key}" if name else key)]
    if isinstance(value, list):
        return [line for i, inner in enumerate(value, 1) for line in lines(inner, f"{name} {i}")]
    return [f"{name}: {'not stated' if value is None else {True: 'yes', False: 'no'}.get(value, value) if isinstance(value, bool) else ' '.join(str(value).split())}"]


def evidence(source: dict[str, Any]) -> str:
    told = source["source_info"]
    return "\n".join(lines(told)) if source["task_type"] == "Data2txt" else told["passages"].strip() if source["task_type"] == "QA" else told.strip()


def stands_alone(sentence: str) -> bool:
    return 6 <= len(sentence.split()) <= 60 and sentence[-1] in ".!" and not ABOUT_THE_TEXT.search(sentence) and not PRONOUN.match(sentence)


def label(spans: list[dict[str, Any]]) -> str | None:
    """None where the marks do not say that something is wrong."""
    if any(s.get("implicit_true") or s.get("due_to_null") for s in spans):
        return None
    return "supported" if not spans else "contradicted" if any("Conflict" in s["label_type"] for s in spans) else "insufficient"


def usable(folder: Path, half: str) -> list[dict[str, Any]]:
    sources = {row["source_id"]: row for row in map(json.loads, (folder / "source_info.jsonl").open(encoding="utf-8"))}
    out = []
    for row in map(json.loads, (folder / "response.jsonl").open(encoding="utf-8")):
        if row["split"] != half or row["quality"] != "good":
            continue
        for start, end in sentences(row["response"]):
            start += len(re.match(r"(?:\s|\d+\.\s|[-*•]\s)*", row["response"][start:end])[0])      # the number or the dot in front of a list item
            sentence = row["response"][start:end].strip()
            verdict = label([s for s in row["labels"] if s["start"] < end and s["end"] > start])
            if sentence and verdict and stands_alone(sentence):
                out.append({"key": digest(row["id"], str(start)), "response": row["id"], "start": start, "end": start + len(sentence), "sentence": sentence, "verdict": verdict,
                            "marks": sorted({s["label_type"] for s in row["labels"] if s["start"] < end and s["end"] > start}), "task": sources[row["source_id"]]["task_type"], "source": sources[row["source_id"]]})
    return sorted(out, key=lambda c: c["key"])


def draw(folder: Path, name: str) -> dict[str, str]:
    half, clean, marked = SAMPLES[name]
    room = Counter({(task, verdict): clean if verdict == "supported" else marked for task in TASKS for verdict in ("supported", "contradicted", "insufficient")})
    cases, answers, used = [], [], set()
    # The rarest kind chooses first. Otherwise the sentences without a mark would use up the sources that have one of each.
    candidates = usable(folder, half)
    there = Counter((c["task"], c["verdict"]) for c in candidates)
    for one in sorted(candidates, key=lambda c: there[c["task"], c["verdict"]]):
        kind = one["task"], one["verdict"]
        if not room[kind] or one["source"]["source_id"] in used:
            continue
        room[kind] -= 1
        used.add(one["source"]["source_id"])
        case_id = "r-" + digest("case", one["response"], str(one["start"]))[:10]       # not the hash it was chosen by: the smallest of many is a small one, and gives the kind away
        cases.append({"id": case_id, "domain": "general", "evidence": {"e1": evidence(one["source"])}, "proposal": one["sentence"], "citations": ["e1"]})
        answers.append({"id": case_id, "family": f"general/rag-{one['source']['source_id']}", "phenomenon": TASKS[one["task"]], "verdict": one["verdict"],
                        "reason": f"RAGTruth response {one['response']}, characters {one['start']} to {one['end']}. Marked by its annotators: {', '.join(one['marks']) or 'nothing'}."})
    for rows in (cases, answers):
        rows.sort(key=lambda r: r["id"])
    print(f"{name}: {len(cases)} cases, {dict(sorted(Counter(a['verdict'] for a in answers).items()))}, fewer than planned: {({kind: n for kind, n in room.items() if n}) or 'none'}")
    return {file.name: "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) for file, rows in zip(paths(name), (cases, answers), strict=True)}


def main() -> int:
    folder, name = Path(sys.argv[1]), sys.argv[2]
    for file, sha in FILES.items():
        if hashlib.sha256((folder / file).read_bytes()).hexdigest() != sha:
            print(f"{file} is not the version that the samples were drawn from.", file=sys.stderr)
            return 1
    record({path: body for path, body in zip(paths(name), draw(folder, name).values(), strict=True)})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
