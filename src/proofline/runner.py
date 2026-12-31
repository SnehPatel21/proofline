"""Runs an approach over a split and writes one self-describing file.

The answers are opened only after every prediction exists. The locked test split needs an explicit flag, a clean
working tree, and leaves a line in benchmark/test-openings.jsonl each time.
"""
from __future__ import annotations

import ast
import hashlib
import json
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .approaches import APPROACHES, make, models_used, prompts_used, uses_model
from .llm import Models
from .stats import score

ROOT = Path(__file__).resolve().parents[2]
SPLITS = ("starter", "development", "validation", "test", "probe", "probe2", "probe3", "aimed", "stress", "brief", "long", "vitaminc-dev", "vitaminc", "vitaminc2", "ragtruth-dev", "probe4", "vitaminc3", "ragtruth")
KEPT_ELSEWHERE = ("ragtruth", "ragtruth-dev")       # the texts in their cases belong to others, so neither the cases nor any words of them are published
# Everything a result depends on. The logs of openings are left out, because opening a set adds a line to them.
SYSTEM = ("src", "starter", "benchmark", "evals", "sandbox", "releases", "pyproject.toml", ":(exclude)benchmark/*-openings.jsonl")


class LockedSplit(RuntimeError):
    pass


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def paths(split: str, root: Path | None = None) -> tuple[Path, Path]:
    root = root or ROOT
    if split == "starter":
        return root / "starter/cases.jsonl", root / "starter/answers.jsonl"
    if split in KEPT_ELSEWHERE:
        return root / f".cache/ragtruth/cases.{split}.jsonl", root / f"benchmark/answers.{split}.jsonl"
    return root / f"benchmark/cases.{split}.jsonl", root / f"benchmark/answers.{split}.jsonl"


def load_answers(split: str, root: Path | None = None) -> list[dict[str, Any]]:
    return [{"phenomenon": row["family"], **row, "family": row["family"] if "/" in row["family"] else f"starter/{row['family']}"}
            for row in read_jsonl(paths(split, root)[1])]


def fingerprint(path: Path) -> str:
    """Of the text and not of the bytes, so that a checkout with other line endings has the same one."""
    return hashlib.sha256(path.read_text("utf-8").encode()).hexdigest()


def git(*args: str) -> str | None:
    """None when git cannot answer: not installed, not a repository, or a folder it does not trust."""
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, encoding="utf-8", check=True).stdout.rstrip()
    except (OSError, subprocess.CalledProcessError):
        return None


def code_id(module: str) -> str:
    """A fingerprint of the code behind a result: one module of this package, everything it imports from the package, and
    their data files. Prompts are not in it, because every run names its prompts with a fingerprint of their own."""
    home = Path(__file__).parent
    found: set[Path] = set()
    todo = [home / f"{module}.py"]
    while todo:
        path = todo.pop()
        if path in found or not path.is_file():
            continue
        found.add(path)
        for node in ast.walk(ast.parse(path.read_text("utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = path.parents[node.level - 1].joinpath(*(node.module or "").split("."))
                todo += [base.with_suffix(".py"), *(base / f"{name.name}.py" for name in node.names)]
    found |= {script for path in found for script in path.parent.glob("*.js")} | set((home / "data").glob("*.json"))
    digest = hashlib.sha256()
    for name, path in sorted((p.relative_to(home).as_posix(), p) for p in found):
        digest.update(f"{name}\n{path.read_text('utf-8')}\n".encode())
    return digest.hexdigest()[:16]


def provenance(module: str) -> dict[str, Any]:
    """When a result was made and by which code. Uncommitted files are named, so a run on unsaved work cannot pass for a release."""
    changed = git("status", "--porcelain", "--untracked-files=all", "--", *SYSTEM)
    return {"created_at": datetime.now(UTC).isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
            "code": {"module": module, "id": code_id(module)},
            "uncommitted": None if changed is None else [line[3:] for line in changed.splitlines()]}


def open_test_split(names: list[str]) -> None:
    now = provenance("approaches")
    if now["commit"] is None or now["uncommitted"] is None:
        raise LockedSplit("Git cannot say which version this is, so the locked test stays closed.")
    if now["uncommitted"]:
        raise LockedSplit("Commit the system before opening the locked test. Uncommitted:\n" + "\n".join(now["uncommitted"]))
    with (ROOT / "benchmark/test-openings.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps({"opened_at": now["created_at"], "commit": now["commit"], "approaches": names}) + "\n")


def without_words(row: dict[str, Any]) -> dict[str, Any]:
    """What a run may say about a text that must not be published: the verdict, where, by whom and how long, and no word of it."""
    kept = {k: row[k] for k in ("verdict", "action", "usage", "model_ms", "replayed_ms", "rules_ms", "latency_ms") if k in row}
    kept["claims"] = [{**{k: c[k] for k in ("verdict", "reason_code", "decided_by", "firm", "start", "end") if k in c}, "quotes": [{k: q[k] for k in ("source", "start", "end")} for q in c["quotes"]]} for c in row["claims"]]
    if row.get("error"):
        kept["error"] = row["error"].split(":")[0]      # what follows may be a reply of the model, and that repeats the text
    return kept | ({"trace": [{k: step[k] for k in ("stage", "outcome", "ms", "full", "brief")} for step in row["trace"]]} if "trace" in row else {})


def timed(decide: Callable[[dict[str, Any]], dict[str, Any]], case: dict[str, Any]) -> dict[str, Any]:
    """The row with the time that the person would have waited. A replayed answer reports the time the model took when it was first asked."""
    started = time.perf_counter()
    row = decide(case)
    return row | {"latency_ms": round((time.perf_counter() - started) * 1000 + row["replayed_ms"], 2)}


def run(name: str, split: str, models: Models | None = None, trial: int = 1, progress: bool = True) -> dict[str, Any]:
    case_file, answer_file = paths(split)
    cases = read_jsonl(case_file)
    if uses_model(name) and models is None:
        raise ValueError(f"{name} needs a model")
    decide = make(name, models, seed=trial)
    rows: dict[str, dict[str, Any]] = {}
    for index, case in enumerate(cases, 1):
        row = timed(decide, {k: v for k, v in case.items() if k != "id"})
        rows[case["id"]] = without_words(row) if split in KEPT_ELSEWHERE else row
        if progress and index % 24 == 0:
            print(f"  {name} trial {trial}: {index}/{len(cases)}", flush=True)
    return {
        "run_id": f"{split}-{name}-t{trial}", "approach": name, "label": APPROACHES[name], "split": split, "trial": trial,
        **provenance("approaches"),
        "dataset_sha256": fingerprint(case_file), "answers_sha256": fingerprint(answer_file), "scorer": code_id("stats"),
        "models": models_used(name, models), "seed": trial if uses_model(name) else None, "prompts": prompts_used(name),
        "score": score(load_answers(split), rows), "rows": rows,
    }


def save(result: dict[str, Any], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{result['run_id']}.json"
    target.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    return target
