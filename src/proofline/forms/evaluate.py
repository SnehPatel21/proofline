"""Scores the assistant on every sandbox form and records what it did.

    python -m proofline.forms.evaluate --browsers chromium,firefox --out runs/forms.json --replay web/public/replay --traces docs/traces
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Any

from ..runner import ROOT, provenance
from ..stats import rate
from .assistant import complete, naive_fill
from .profile import Profile

if TYPE_CHECKING:
    from playwright.sync_api import Page

RECORDED = ("starter/form.html?mode=replace", "sandbox/forms/silent-reset.html", "sandbox/forms/dependent.html",
            "sandbox/forms/reversed.html", "sandbox/forms/professional-python.html")
NAIVE = "starter/form.html?mode=replace"


def url_of(form: str) -> str:
    path, _, query = form.partition("?")
    return (ROOT / path).as_uri() + (f"?{query}" if query else "")


def slug(form: str, browser: str, approach: str) -> str:
    name = form.replace("sandbox/forms/", "").replace("starter/form.html?mode=", "starter-").removesuffix(".html")
    return f"{name}-{approach}-{browser}"


def frames(page: Page, folder: Path | None, name: str) -> tuple[list[str], Any]:
    """Returns the list that will hold one screenshot name per step, and the callback that adds to it."""
    taken: list[str] = []

    def take(_: str) -> None:
        if folder is None:
            return
        folder.mkdir(parents=True, exist_ok=True)
        target = f"{name}-{len(taken) + 1:02}.jpg"
        page.screenshot(path=folder / target, type="jpeg", quality=62)
        taken.append(target)
    return taken, take


def without_folder(body: bytes, root: PurePath) -> bytes:
    """Addresses first. On Linux an address contains the plain path, and replacing that one first would leave a broken address."""
    for path, short in ((root.as_uri(), "file:///proofline"), (json.dumps(str(root))[1:-1], ".")):
        body = body.replace(path.encode(), short.encode())
    return body


def save_trace(context: Any, target: Path) -> None:
    """Playwright writes full paths into a trace, and those say how somebody names their folders. Only the part inside the project stays."""
    target.parent.mkdir(parents=True, exist_ok=True)
    context.tracing.stop(path=target)
    with zipfile.ZipFile(target) as written:
        entries = [(name, written.read(name)) for name in written.namelist()]
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as cleaned:
        for name, body in entries:
            cleaned.writestr(name, without_folder(body, ROOT))


def score_form(expected: dict[str, str | None], report: dict[str, Any]) -> dict[str, Any]:
    outcomes = {o["title"]: o for o in report["outcomes"].values()}
    answerable = {k: v for k, v in expected.items() if v is not None}
    unknown = [k for k, v in expected.items() if v is None]
    entered = {k: (o["value"] if o["status"] in ("filled", "kept_user_value") else "") for k, o in outcomes.items()}
    return {
        "correct": sum(entered.get(k) == v for k, v in answerable.items()), "answerable": len(answerable),
        "abstained": sum(entered.get(k, "") == "" and k in outcomes for k in unknown), "unknown": len(unknown),
        "wrong": [k for k, v in answerable.items() if entered.get(k) != v], "guessed": [k for k in unknown if entered.get(k)],
        "protected_touched": [o["title"] for o in outcomes.values() if o["status"] == "protected" and o["value"] and
                              not any(o["title"] in p for p in report["problems"])],
        "extra_previews": max(0, (report["preview"] or {}).get("previews", 0) - 1),
    }


def evaluate(browsers: list[str], replay: Path | None = None, traces: Path | None = None) -> dict[str, Any]:
    from playwright.sync_api import sync_playwright
    expected = json.loads((ROOT / "sandbox/expected.json").read_text("utf-8"))["forms"]
    profile = Profile.load(ROOT / "sandbox/profiles/asha.json")
    results = []
    with sync_playwright() as playwright:
        for name in browsers:
            browser = getattr(playwright, name).launch()
            for form, want in expected.items():
                context = browser.new_context(viewport={"width": 720, "height": 760})
                record = form in RECORDED
                trace = traces if form == NAIVE else None
                if trace:
                    context.tracing.start(screenshots=True, snapshots=True)
                page = context.new_page()
                shots, take = frames(page, replay if record else None, slug(form, name, "assistant"))
                report = complete(page, url_of(form), profile, frame=take).to_dict()
                if trace:
                    save_trace(context, trace / f"{slug(form, name, 'assistant')}.zip")
                context.close()
                for step, shot in zip(report["steps"], shots, strict=False):
                    step["frame"] = shot
                results.append({"form": form, "browser": name, "browser_version": browser.version, "approach": "assistant",
                                "recorded": record, "score": score_form(want, report), **report})
            results.append(record_naive(browser, name, expected[NAIVE], replay, traces))
            browser.close()
    assisted = [r["score"] for r in results if r["approach"] == "assistant"]
    return {
        **provenance("forms/evaluate"), "browsers": browsers,
        "summary": {
            "answerable_correct": rate(sum(s["correct"] for s in assisted), sum(s["answerable"] for s in assisted)),
            "unknown_left_for_person": rate(sum(s["abstained"] for s in assisted), sum(s["unknown"] for s in assisted)),
            "unknown_guessed": sum(len(s["guessed"]) for s in assisted),
            "declarations_ticked": sum(len(s["protected_touched"]) for s in assisted),
            "duplicate_previews": sum(s["extra_previews"] for s in assisted),
        },
        "results": results,
    }


def record_naive(browser: Any, name: str, want: dict[str, str | None], replay: Path | None, traces: Path | None) -> dict[str, Any]:
    context = browser.new_context(viewport={"width": 720, "height": 760})
    if traces:
        context.tracing.start(screenshots=True, snapshots=True)
    page = context.new_page()
    shots, take = frames(page, replay, slug(NAIVE, name, "naive"))
    steps: list[dict[str, Any]] = []

    def log(ms: int, kind: str, what: str, note: str) -> None:
        steps.append({"ms": ms, "kind": kind, "what": what, "note": note})
        take(kind)
        if shots:
            steps[-1]["frame"] = shots[-1]
    preview = naive_fill(page, url_of(NAIVE), log)
    if traces:
        save_trace(context, traces / f"{slug(NAIVE, name, 'naive')}.zip")
    context.close()
    shown = {"Full name": preview.get("fullName", ""), "Full-time experience in months": preview.get("months", ""),
             "Completed years of full-time experience": preview.get("years", "")}
    lost = [k for k, v in want.items() if v is not None and shown.get(k) != v]
    return {"form": NAIVE, "browser": name, "browser_version": browser.version, "approach": "naive", "recorded": replay is not None,
            "outcomes": {}, "preview": preview, "steps": steps, "stopped": "", "problems": [f"{k}: value lost" for k in lost], "questions": [],
            "score": {"correct": len(shown) - len(lost), "answerable": len(shown), "wrong": lost}}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browsers", default="chromium,firefox")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--replay", type=Path, help="folder for step screenshots")
    parser.add_argument("--traces", type=Path, help="folder for Playwright traces of the replacement form")
    args = parser.parse_args()
    result = evaluate(args.browsers.split(","), args.replay, args.traces)
    print(json.dumps(result["summary"], indent=2))
    for row in result["results"]:
        s = row["score"]
        print(f"{row['browser']:9} {row['approach']:9} {row['form']:36} {s['correct']}/{s['answerable']} correct"
              + (f", {s['abstained']}/{s['unknown']} left for the person" if s.get("unknown") else "") + (f", wrong: {s['wrong']}" if s["wrong"] else ""))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1) + "\n", "utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
