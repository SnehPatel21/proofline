"""The release gate. It reads the published run files, so it needs no model and runs on every push.

    proofline gate

Two things block a release:

1. A published result that this code did not make, or that was made with unsaved changes or on other cases.
2. A false claim that the last release stopped and this one approves. One is enough, however many other cases got better,
   because an approval is the only verdict that nobody looks at again.

The second rule reads only the sets that may be used for tuning. A gate needs cases that one is allowed to fix. The fresh
sets are for measuring, and a system tuned until it passes them would leave nothing to measure with.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

from .model import SUPPORTED
from .report import BEFORE, CURRENT, trials
from .runner import ROOT, code_id, load_answers, paths

TUNED_ON = ("starter", "development", "validation", "probe", "probe2", "stress", "brief", "long", "vitaminc-dev", "vitaminc")
OTHERS = ("keel", "rewrite", "forms", "sweep")


def out_of_date(result: dict[str, Any], cases: str | None = None) -> str | None:
    """Why a published result does not describe this code, or None. `cases` is the fingerprint of today's case file."""
    made_by = result.get("code")
    if not made_by:
        return "does not say which code made it"
    if made_by["id"] != code_id(made_by["module"]):
        return "was made by other code"
    if result["uncommitted"] is None:
        return "was made where git could not say whether everything was saved"
    if result["uncommitted"]:
        return f"was made with unsaved changes in {', '.join(result['uncommitted'])}"
    if cases and result["dataset_sha256"] != cases:
        return "was made on other cases"
    return None


def newly_approved(answers: list[dict[str, Any]], old: list[dict[str, Any]], new: list[dict[str, Any]]) -> list[str]:
    """False claims that some repeat of the new version approves and no repeat of the old one did."""
    def approved(runs: list[dict[str, Any]]) -> set[str]:
        return {i for run in runs for i, row in run["rows"].items() if row["verdict"] == SUPPORTED and not row.get("error")}
    slipped = approved(new) - approved(old)
    return [a["id"] for a in answers if a["verdict"] != SUPPORTED and a["id"] in slipped]


def blockers() -> list[str]:
    found = []
    for path in [*sorted((ROOT / "runs" / CURRENT).glob("*.json")), *(ROOT / f"runs/{name}.json" for name in OTHERS)]:
        name = path.relative_to(ROOT).as_posix()
        if not path.exists():
            found.append(f"{name} is missing.")
            continue
        result = json.loads(path.read_text("utf-8"))
        cases = hashlib.sha256(paths(result["split"])[0].read_text("utf-8").encode()).hexdigest() if "split" in result else None
        if why := out_of_date(result, cases):
            found.append(f"{name} {why}.")
    for split in TUNED_ON:
        old, new = trials(BEFORE, split, "C"), trials(CURRENT, split, "C")
        if not old or not new:
            continue
        answers = load_answers(split)
        families = {a["id"]: a["family"] for a in answers}
        found += [f"{split}: {BEFORE} stopped the false claim {i} ({families[i]}) and {CURRENT} approves it." for i in newly_approved(answers, old, new)]
    return found
