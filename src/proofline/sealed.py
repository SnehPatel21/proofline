"""Claims that somebody else wrote, run once by a system that was frozen before anybody here saw them.

    proofline seal claims.jsonl            for the author: is the file complete, and what is its fingerprint?
    proofline unseal NAME claims.jsonl     for the maintainer: run it, once, and publish everything

Whoever writes both the checks and the examples is hard on the examples they thought of. This is the way to be tested by
somebody else, and it leaves no room to look first:

1. The author writes the claims, one JSON object a line, and shows them to nobody:
   {"claim": "I led the audit.", "evidence": {"e1": "I helped with the audit."}, "verdict": "contradicted", "why": "helped is not led"}
2. `proofline seal` checks the form and prints a fingerprint. It says nothing about how Proofline would answer. The author sends the fingerprint only.
3. The fingerprint goes into benchmark/sealed.jsonl and is committed. From then on neither side can change a claim or an answer.
4. The author sends the file, and `proofline unseal` runs it. The opening is written down before the first claim is read, so a run
   that breaks off is on record too. There is no second one.

The result holds every claim with every answer, however it turns out, and the release gate asks for it. Claims from real people's
papers must not be published. A set of those is sealed with `--private`, and then its result holds the counts and no sentence.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .approaches import make, models_used, prompts_used
from .llm import Models
from .model import LABELS
from .runner import ROOT, code_id, git, provenance, timed
from .stats import score

SEALS, OPENINGS = "benchmark/sealed.jsonl", "benchmark/sealed-openings.jsonl"
SYSTEMS = ("C", "C-reader-only", "B", "A")
DOMAINS = ("resume", "general")
FIELDS = {"claim", "evidence", "verdict", "why", "domain", "citations", "kind"}


class Refused(ValueError):
    pass


def fingerprint(text: str) -> str:
    """Line endings change when a file is mailed. Nothing else may."""
    return hashlib.sha256(text.replace("\r\n", "\n").encode()).hexdigest()


def read(text: str) -> list[dict[str, Any]]:
    """The claims, or every reason why the file is not complete."""
    found, wrong, seen = [], [], {}
    for number, line in enumerate(text.splitlines(), 1):
        if not line.strip():
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError as problem:
            wrong.append(f"line {number}: not JSON ({problem.msg})")
            continue
        if whys := list(_problems(item)):
            wrong += [f"line {number}: {why}" for why in whys]
            continue
        item = {"domain": "resume", "citations": list(item["evidence"]), "kind": "", "why": "", **item}
        same = json.dumps([item["claim"], item["evidence"]], sort_keys=True)
        if same in seen:
            wrong.append(f"line {number}: the same claim and evidence as line {seen[same]}")
        seen[same] = number
        found.append(item)
    if wrong or not found:
        raise Refused("\n".join(wrong) or "The file holds no claims.")
    return found


def _problems(item: Any) -> Iterator[str]:
    if not isinstance(item, dict):
        yield "not a JSON object"
        return
    if extra := set(item) - FIELDS:
        yield f"unknown fields: {', '.join(sorted(extra))}"
    if not isinstance(item.get("claim"), str) or not item["claim"].strip():
        yield "no claim"
    evidence = item.get("evidence")
    if not isinstance(evidence, dict) or not evidence or not all(isinstance(v, str) and v.strip() for v in evidence.values()):
        yield 'evidence has to be named texts, like {"e1": "…"}'
    elif not isinstance(cited := item.get("citations", []), list) or set(map(str, cited)) - set(evidence):
        yield "cites a source that is not in its evidence"
    if item.get("verdict") not in LABELS:
        yield f"the verdict has to be one of {', '.join(LABELS)}"
    if item.get("domain", "resume") not in DOMAINS:
        yield f"the domain has to be one of {', '.join(DOMAINS)}"


def rows_of(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()] if path.exists() else []


def _seal(name: str, text: str, root: Path) -> dict[str, Any]:
    """The seal that was committed, not the one in the file on the disk."""
    committed = [json.loads(line) for line in (git("show", f"HEAD:{SEALS}") or "").splitlines() if line.strip()]
    seal = next((s for s in committed if s["name"] == name), None)
    if seal is None:
        raise Refused(f"No seal called {name} is committed in {SEALS}. Commit its fingerprint before anybody opens the file.")
    if seal["sha256"] != fingerprint(text):
        raise Refused(f"This is not the file that was sealed as {name}.")
    if any(o["name"] == name for o in rows_of(root / OPENINGS)):
        raise Refused(f"{name} has been opened already, and there is only one run.")
    return seal


def unseal(name: str, text: str, models: Models, version: str, root: Path = ROOT, systems: tuple[str, ...] = SYSTEMS) -> dict[str, Any]:
    seal, made = _seal(name, text, root), provenance("approaches")
    if made["uncommitted"] is None or made["uncommitted"]:
        raise Refused("Commit first. The result has to say which version it belongs to.")
    release = root / f"releases/{version}.json"
    if not release.exists() or json.loads(release.read_text("utf-8"))["code"]["approaches"] != code_id("approaches"):
        raise Refused(f"This is not the frozen code of {version}, so the run would say nothing about the release.")
    claims = read(text)
    with (root / OPENINGS).open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps({"name": name, "opened_at": made["created_at"], "commit": made["commit"], "sha256": seal["sha256"]}) + "\n")
    named, results = {f"{name}-{i}": claim for i, claim in enumerate(claims, 1)}, {}
    for system in systems:
        decide = make(system, models, seed=1)
        rows = {i: timed(decide, {"domain": c["domain"], "evidence": c["evidence"], "proposal": c["claim"], "citations": c["citations"]}) for i, c in named.items()}
        results[system] = {"models": models_used(system, models), "prompts": prompts_used(system), "score": score(answers(named), rows), "rows": rows}
    if seal.get("private"):
        return {**made, "name": name, "version": version, "seal": seal, "systems": {system: {k: v for k, v in r.items() if k != "rows"} for system, r in results.items()}}
    return {**made, "name": name, "version": version, "seal": seal, "claims": named, "systems": results}


def answers(claims: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"id": i, "family": f"{c['domain']}/{i}", "phenomenon": c["kind"], "verdict": c["verdict"]} for i, c in claims.items()]


def gaps(root: Path = ROOT) -> list[str]:
    """What the release gate asks: whatever was opened is published, whole, and as it was sealed."""
    seals, opened = {s["name"]: s for s in rows_of(root / SEALS)}, Counter(o["name"] for o in rows_of(root / OPENINGS))
    found = [f"The sealed set {name} was opened {times} times." for name, times in opened.items() if times > 1]
    for name in opened:
        path = root / f"runs/sealed/{name}.json"
        if not path.exists():
            found.append(f"The sealed set {name} was opened and its result is not published.")
            continue
        result = json.loads(path.read_text("utf-8"))
        claims, runs = result.get("claims", {}), result["systems"]
        if name not in seals or result["seal"] != seals[name]:
            found.append(f"The result of the sealed set {name} belongs to another seal.")
        elif seals[name].get("private"):
            found += [f"The result of the sealed set {name} holds claims, and it was sealed as private."] if claims or any("rows" in r for r in runs.values()) else []
            found += [f"The result of the sealed set {name} is not complete."] if set(runs) != set(SYSTEMS) or any(r["score"]["cases"] != seals[name]["claims"] for r in runs.values()) else []
        elif len(claims) != seals[name]["claims"] or set(runs) != set(SYSTEMS) or any(set(r["rows"]) != set(claims) for r in runs.values()):
            found.append(f"The result of the sealed set {name} is not complete.")
        elif any(json.loads(json.dumps(score(answers(claims), r["rows"]))) != r["score"] for r in runs.values()):
            found.append(f"The result of the sealed set {name} does not have the score that its answers give.")
    return found
