"""Draw a sample of claims that other people wrote and labelled.

    python benchmark/external.py path/to/vitaminc.zip vitaminc3       the sample that measures v0.4
    python benchmark/external.py path/to/vitaminc.zip vitaminc2       the one that measured v0.3
    python benchmark/external.py path/to/vitaminc.zip vitaminc        the one that measured v0.2
    python benchmark/external.py path/to/vitaminc.zip vitaminc-dev    a sample to develop with
    python benchmark/external.py path/to/vitaminc.zip sweep           the number checks alone on all 63,054 development rows, into runs/sweep.json
    python benchmark/external.py --check                              fail if a sample file does not match its recorded hash

The author of a benchmark knows its answers, and so do the author's rules. VitaminC has neither problem: its claims were
written and labelled by other people, about edits that a third group of people made to Wikipedia. Each claim comes with two
versions of one passage. One version supports it and the other refutes it or no longer says it, so the pair can only be
won by reading.

    Tal Schuster, Adam Fisch, Regina Barzilay: Get Your Vitamin C! Robust Fact Verification with Contrastive Evidence,
    NAACL 2021. https://github.com/TalSchuster/VitaminC
    The data is licensed under CC BY-SA 3.0, and so are the files this script writes.

The rule for the sample: only edits made by Wikipedia's own authors ("real"), only claims with exactly one supporting and
one other passage, one claim per edit, and the first N by a hash of the edit and the claim. Nobody picks a case. When a
version is finished, the next one is measured on the next N, because by then somebody has read the mistakes in the first N.
The files hold tokenised text, so spaces before punctuation are taken out. Many passages say "the film" where the claim
names it, so the title of the article goes in front of its passage. Nothing else is changed.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABEL = {"SUPPORTS": "supported", "REFUTES": "contradicted", "NOT ENOUGH INFO": "insufficient"}
SAMPLES = {"vitaminc": ("test", 0, 100), "vitaminc2": ("test", 100, 200), "vitaminc3": ("test", 200, 300), "vitaminc-dev": ("dev", 0, 60)}       # VitaminC's own file, and which edits of it
TOKENS = {"-LRB-": "(", "-RRB-": ")", "-LSB-": "[", "-RSB-": "]", "-LCB-": "{", "-RCB-": "}", "-COLON-": ":", "``": '"', "''": '"'}


def digest(*parts: str) -> str:
    return hashlib.sha256("|".join(("proofline", "vitaminc", *parts)).encode()).hexdigest()


def plain(text: str) -> str:
    """"1000 guests ." is "1000 guests." again."""
    for token, sign in TOKENS.items():
        text = text.replace(token, sign)
    text = re.sub(r"\s+([.,;:!?%)\]])", r"\1", text)
    text = re.sub(r"([(\[$£€])\s+", r"\1", text)
    text = re.sub(r"\s+('s|n't|'re|'ve|'ll|'d|'m)\b", r"\1", text)
    text = re.sub(r"(\d) (st|nd|rd|th)\b", r"\1\2", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def differs_in(one: str, other: str) -> str:
    """What the edit changed: a figure, or only words."""
    def figures(text: str) -> Counter[str]:
        return Counter(re.findall(r"\d[\d.,]*", text))
    return "a figure" if figures(one) != figures(other) else "words"


def pairs(archive: Path, split: str) -> list[tuple[dict, dict]]:
    """Every usable pair, best hash first, one per edit."""
    edits: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    with zipfile.ZipFile(archive) as z, z.open(f"vitaminc/{split}.jsonl") as rows:
        for line in rows:
            row = json.loads(line)
            if row["revision_type"] == "real":
                edits[row["case_id"]][row["claim"]].append(row)
    out = []
    for edit, claims in edits.items():
        usable = [(digest(edit, claim), rows) for claim, rows in claims.items()
                  if len(rows) == 2 and sum(r["label"] == "SUPPORTS" for r in rows) == 1 and rows[0]["evidence"] != rows[1]["evidence"]]
        if usable:
            out.append(min(usable, key=lambda u: u[0]))
    return [tuple(rows) for _, rows in sorted(out, key=lambda u: u[0])]


def draw(archive: Path, name: str) -> dict[str, str]:
    cases, answers = [], []
    split, first, last = SAMPLES[name]
    for rows in pairs(archive, split)[first:last]:
        family = "general/" + digest(rows[0]["case_id"], rows[0]["claim"])[:10]
        for row in rows:
            case_id = "v-" + digest("case", row["unique_id"])[:10]
            passage = f"This passage is from the article \u201c{plain(row['page'])}\u201d. {plain(row['evidence'])}"
            cases.append({"id": case_id, "domain": "general", "evidence": {"e1": passage}, "proposal": plain(row["claim"]), "citations": ["e1"]})
            answers.append({"id": case_id, "family": family, "phenomenon": f"the edit changed {differs_in(rows[0]['evidence'], rows[1]['evidence'])}", "verdict": LABEL[row["label"]],
                            "reason": f"VitaminC {row['unique_id']}, labelled {row['label']}. Wikipedia: {plain(row['page'])}, revision {row['wiki_revision_id']}."})
    for rows in (cases, answers):
        rows.sort(key=lambda r: r["id"])
    files = {f"{kind}.{name}.jsonl": "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows) for kind, rows in (("cases", cases), ("answers", answers))}
    print(f"{name}: {len(cases)} cases, {dict(sorted(Counter(a['verdict'] for a in answers).items()))}, {dict(Counter(a['phenomenon'] for a in answers))}")
    return files


def sweep(archive: Path) -> dict:
    """What the number checks do on their own, without any model. A refutation of a supported claim is a mistake nothing can repair."""
    from proofline.engine import verify
    from proofline.runner import provenance
    made, rows, refuted, wrongly = provenance("engine"), Counter(), Counter(), []
    with zipfile.ZipFile(archive) as z, z.open("vitaminc/dev.jsonl") as lines:
        for line in lines:
            row = json.loads(line)
            found = verify({"domain": "general", "proposal": plain(row["claim"]), "evidence": {"e1": plain(row["evidence"])}, "citations": ["e1"]})
            truth = LABEL[row["label"]]
            rows[truth] += 1
            if found.verdict == "contradicted":
                refuted[truth] += 1
                if truth == "supported":
                    wrongly.append(row["unique_id"])
    return {**made, "source": "VitaminC, dev.jsonl", "rows": dict(sorted(rows.items())), "refuted": dict(sorted(refuted.items())), "supported_claims_refuted": sorted(wrongly)}


def record(files: dict[Path, str]) -> None:
    """Writes the files and remembers their fingerprints."""
    for path, body in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, "utf-8", newline="\n")
    known = recorded() | {path.name: hashlib.sha256(body.encode()).hexdigest() for path, body in files.items()}
    (ROOT / "external.json").write_text(json.dumps(dict(sorted(known.items())), indent=2) + "\n", "utf-8", newline="\n")


def recorded() -> dict[str, str]:
    file = ROOT / "external.json"
    return json.loads(file.read_text("utf-8")) if file.exists() else {}


def check() -> int:
    from proofline.runner import KEPT_ELSEWHERE, fingerprint, paths
    known, elsewhere = recorded(), {paths(name)[0].name: paths(name)[0] for name in KEPT_ELSEWHERE}
    away = sorted(name for name, path in elsewhere.items() if name in known and not path.exists())
    wrong = [name for name, sha in known.items() if name not in away and (not (path := elsewhere.get(name, ROOT / name)).exists() or fingerprint(path) != sha)]
    print(f"changed: {wrong}" if wrong else "external samples match their recorded hashes" + (f"; not on this computer: {', '.join(away)}" if away else ""))
    return 1 if wrong else 0


def main() -> int:
    if "--check" in sys.argv:
        return check()
    if sys.argv[2:] == ["sweep"]:
        result = sweep(Path(sys.argv[1]))
        (ROOT.parent / "runs/sweep.json").write_text(json.dumps(result, indent=1) + "\n", "utf-8", newline="\n")
        print({k: f"{result['refuted'].get(k, 0)} of {n} refuted" for k, n in result["rows"].items()})
        return 0
    record({ROOT / name: body for name, body in draw(Path(sys.argv[1]), sys.argv[2]).items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
