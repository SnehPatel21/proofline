"""Compile the plain-text families into split case files and separate answer files.

    python benchmark/build.py          write the files
    python benchmark/build.py --check  fail if the committed files are stale

The split is decided by a hash of the family name within each domain, so nobody
picks which families are locked. Case IDs are opaque hashes: they carry no
label, no order and no family name. The files in ADDED came later, and each is a split of its own.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABEL = {"S": "supported", "C": "contradicted", "I": "insufficient"}
SPLIT = {"resume": (48, 16, 16), "keel": (24, 8, 8)}
NAMES = ("development", "validation", "test")
ADDED = {"probe": (40, 2), "probe2": (40, 2), "probe3": (40, 2), "probe4": (40, 2), "aimed": (30, 2), "stress": (145, 1), "brief": (50, 2), "long": (22, 2)}      # families in the file, lines per family
VERSION = "1"
TOOL_CALL = re.compile(r"^([a-z_]+) (\{.*\})$")


def digest(*parts: str) -> str:
    return hashlib.sha256("|".join(("proofline", VERSION, *parts)).encode()).hexdigest()


def parse(domain: str) -> list[dict]:
    families: list[dict] = []
    for number, raw in enumerate((ROOT / "source" / f"{domain}.txt").read_text("utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or (line.startswith("#") and not line.startswith("## ")):
            continue
        where = f"{domain}.txt:{number}"
        if line.startswith("## "):
            name, phenomenon, *rest = (part.strip() for part in line[3:].split("|"))
            families.append({"name": name, "phenomenon": phenomenon, "domain": rest[0] if rest else domain, "evidence": {}, "variants": []})
        elif match := re.match(r"^(e\d+): (.+)$", line):
            families[-1]["evidence"][match[1]] = match[2]
        elif match := re.match(r"^> ([SCI]) \[([^\]]*)\] (.+?) :: (.+)$", line):
            text = match[3].strip()
            call = TOOL_CALL.match(text)
            citations = [c.strip() for c in match[2].split(",") if c.strip()]
            unknown = set(citations) - set(families[-1]["evidence"])
            if unknown:
                raise ValueError(f"{where}: citation {unknown} does not exist")
            families[-1]["variants"].append({
                "proposal": {"tool": call[1], "args": json.loads(call[2])} if call else text,
                "citations": citations,
                "verdict": LABEL[match[1]],
                "reason": match[4].strip(),
            })
        else:
            raise ValueError(f"{where}: cannot parse {line!r}")
    expected, lines = ADDED[domain] if domain in ADDED else (sum(SPLIT[domain]), 2)
    for family in families:
        if len(family["variants"]) != lines:
            raise ValueError(f"{domain}/{family['name']}: expected {lines} lines")
    names = [f["name"] for f in families]
    if len(set(names)) != len(names) or len(names) != expected:
        raise ValueError(f"{domain}: {len(names)} families, expected {expected} unique")
    return families


def add(family: dict, cases: list[dict], answers: list[dict]) -> None:
    domain = family["domain"]
    for index, variant in enumerate(family["variants"]):
        case_id = "c-" + digest("case", domain, family["name"], str(index))[:10]
        cases.append({"id": case_id, "domain": domain, "evidence": family["evidence"],
                      "proposal": variant["proposal"], "citations": variant["citations"]})
        answers.append({"id": case_id, "family": f"{domain}/{family['name']}", "phenomenon": family["phenomenon"],
                        "verdict": variant["verdict"], "reason": variant["reason"]})


def build() -> dict[str, str]:
    cases: dict[str, list[dict]] = {name: [] for name in (*NAMES, *ADDED)}
    answers: dict[str, list[dict]] = {name: [] for name in (*NAMES, *ADDED)}
    for domain in SPLIT:
        ordered = sorted(parse(domain), key=lambda f: digest("split", domain, f["name"]))
        start = 0
        for split, size in zip(NAMES, SPLIT[domain], strict=False):
            for family in ordered[start:start + size]:
                add(family, cases[split], answers[split])
            start += size
    for split in ADDED:
        for family in parse(split):
            add(family, cases[split], answers[split])
    ids = Counter(case["id"] for rows in cases.values() for case in rows)
    if repeated := {answer["family"] for rows in answers.values() for answer in rows if ids[answer["id"]] > 1}:
        raise ValueError(f"used by two sets, so their cases would share an ID: {', '.join(sorted(repeated))}")
    files = {}
    for split in (*NAMES, *ADDED):
        for kind, rows in (("cases", cases[split]), ("answers", answers[split])):
            rows.sort(key=lambda row: row["id"])
            files[f"{kind}.{split}.jsonl"] = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    manifest = {
        "dataset_version": VERSION,
        "families": sum(sum(s) for s in SPLIT.values()),
        "cases": sum(len(cases[split]) for split in NAMES),
        "splits": {split: {"families": len({a["family"] for a in answers[split]}),
                           "cases": len(cases[split]),
                           "labels": dict(sorted(Counter(a["verdict"] for a in answers[split]).items()))}
                   for split in (*NAMES, *ADDED)},
        "sha256": {name: hashlib.sha256(body.encode()).hexdigest() for name, body in sorted(files.items())},
    }
    files["manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    return files


def main() -> int:
    files = build()
    if "--check" in sys.argv:
        stale = [n for n, body in files.items()
                 if not (ROOT / n).exists() or (ROOT / n).read_text("utf-8") != body]
        print(f"stale: {stale}" if stale else "benchmark files are up to date")
        return 1 if stale else 0
    for name, body in files.items():
        (ROOT / name).write_text(body, "utf-8", newline="\n")
    print(files["manifest.json"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
