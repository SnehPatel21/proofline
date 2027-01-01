"""Records what Proofline says about the examples on the website's front page.

    python tools/front.py            asks the typed checks and the complete system, and writes web/content/front-results.json
    python tools/front.py --check    asks only the typed checks, and fails when they no longer say what is on record

The page runs the typed checks again in the visitor's browser. The complete system needs a graphics card, so its answer
is shown as a recording.
"""
from __future__ import annotations

import json
import sys
from typing import Any

from proofline.engine import verify
from proofline.runner import ROOT, code_id

STORIES, RESULTS = ROOT / "web/content/front.json", ROOT / "web/content/front-results.json"


def cases() -> dict[str, dict[str, Any]]:
    """Every call and every sentence, under the name that the page uses for it."""
    found = {}
    for story in json.loads(STORIES.read_text("utf-8"))["stories"]:
        for one in story.get("tries", []):
            asked = {"question": story["asked"]} if story["domain"] == "keel" else {}
            known = {**asked, **story["evidence"]}
            if "call" in one:
                found[f"{story['id']}/{one['id']}/call"] = {"domain": story["domain"], "proposal": one["call"], "evidence": known, "citations": list(known)}
            read = {**known, **({"result": one["result"]} if "result" in one else {})}
            found[f"{story['id']}/{one['id']}/line"] = {"domain": story["domain"], "proposal": one["line"], "evidence": read, "citations": list(read)}
    return found


def by_checks(case: dict[str, Any]) -> dict[str, Any]:
    decision = verify(case).to_dict()
    return {"verdict": decision["verdict"], "claims": decision["claims"]}


def main() -> int:
    if "--check" in sys.argv:
        saved = json.loads(RESULTS.read_text("utf-8"))["rows"]
        changed = [name for name, case in cases().items() if saved.get(name, {}).get("checks") != by_checks(case)]
        print("\n".join(f"{name}: the typed checks say something else now" for name in changed) or "The front page shows what the typed checks say.")
        return 1 if changed or set(saved) != set(cases()) else 0
    from proofline.grounding import GroundingJudge
    from proofline.llm import Models
    judge, rows = GroundingJudge(Models.load(max_calls=200)), {}
    for name, case in cases().items():
        decision = verify(case, judge)
        if decision.error:
            raise SystemExit(f"{name}: {decision.error}")
        rows[name] = {"checks": by_checks(case), "full": {k: v for k, v in decision.to_dict().items() if k in ("verdict", "claims", "trace")}}
        print(f"{name}: {rows[name]['checks']['verdict']}, complete system {decision.verdict}")
    RESULTS.write_text(json.dumps({"code": code_id("approaches"), "rows": rows}, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
