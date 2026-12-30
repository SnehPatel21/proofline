"""Runs an approach over a split and writes one self-describing file.

The answers are opened only after every prediction exists. The locked test split needs an explicit flag, a clean
working tree, and leaves a line in benchmark/test-openings.jsonl each time.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .approaches import APPROACHES, make, prompts_used
from .llm import Session
from .stats import score

ROOT = Path(__file__).resolve().parents[2]
SPLITS = ("starter", "development", "validation", "test", "probe")


class LockedSplit(RuntimeError):
    pass


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def paths(split: str) -> tuple[Path, Path]:
    if split == "starter":
        return ROOT / "starter/cases.jsonl", ROOT / "starter/answers.jsonl"
    return ROOT / f"benchmark/cases.{split}.jsonl", ROOT / f"benchmark/answers.{split}.jsonl"


def load_answers(split: str) -> list[dict[str, Any]]:
    return [{"phenomenon": row["family"], **row, "family": row["family"] if "/" in row["family"] else f"starter/{row['family']}"}
            for row in read_jsonl(paths(split)[1])]


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def open_test_split(names: list[str]) -> None:
    dirty = git("status", "--porcelain", "--", "src", "benchmark/source", "benchmark/build.py")
    if dirty:
        raise LockedSplit("Commit the system before opening the locked test. Uncommitted:\n" + dirty)
    with (ROOT / "benchmark/test-openings.jsonl").open("a", encoding="utf-8", newline="\n") as log:
        log.write(json.dumps({"opened_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                              "commit": git("rev-parse", "HEAD"), "approaches": names}) + "\n")


def run(name: str, split: str, session: Session | None = None, trial: int = 1, progress: bool = True) -> dict[str, Any]:
    case_file, _ = paths(split)
    cases = read_jsonl(case_file)
    decide = make(name, session, seed=trial)
    rows: dict[str, dict[str, Any]] = {}
    for index, case in enumerate(cases, 1):
        started = time.perf_counter()
        row = decide({k: v for k, v in case.items() if k != "id"})
        elapsed = (time.perf_counter() - started) * 1000
        # A replayed answer reports the time the model took when it was first asked.
        row["latency_ms"] = round(elapsed + (row["model_ms"] or 0 if row.get("replayed") else 0), 2)
        rows[case["id"]] = row
        if progress and index % 24 == 0:
            print(f"  {name} trial {trial}: {index}/{len(cases)}", flush=True)
    uses_model = name not in ("A", "C-no-judge")
    return {
        "run_id": f"{split}-{name}-t{trial}", "approach": name, "label": APPROACHES[name], "split": split, "trial": trial,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": git("rev-parse", "HEAD"),
        "dataset_sha256": hashlib.sha256(case_file.read_text("utf-8").encode()).hexdigest(),
        "model": session.provider.name if uses_model and session else None,
        "temperature": getattr(session.provider, "temperature", None) if uses_model and session else None,
        "seed": trial if uses_model else None, "prompts": prompts_used(name),
        "score": score(load_answers(split), rows), "rows": rows,
    }


def save(result: dict[str, Any], folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{result['run_id']}.json"
    target.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    return target
