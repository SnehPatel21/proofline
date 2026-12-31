"""Runs the assistant on forms that other people wrote for other purposes.

    python -m proofline.forms.outside sandbox/outside-1.json --fetch
    python -m proofline.forms.outside sandbox/outside-1.json --out runs/outside-1.json

The pages stay with their authors. The key names the repository, the commit and the fingerprint of every file, `--fetch`
gets them from there, and a file that differs is not used. While a page is open nothing can leave this computer.
Fields are told apart by their place on the page, because most of these pages give them no name that a script could use.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import urllib.parse
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from ..runner import ROOT, fingerprint, provenance
from ..stats import rate
from .assistant import complete
from .evaluate import BROWSERS, SENDS, WITNESS, look
from .profile import Profile

FOLDER = ROOT / ".cache/outside"
NUMBER = re.compile(r"\d[\d ()-]+\d")
TOLD = ("needs_person", "left_blank", "protected")
WORST_FIRST = ("wrong", "guessed", "refused", "left", "kept", "right")


class Changed(ValueError):
    """A page is not the one that the key was written for."""


def kept_at(repo: str, path: str, folder: Path = FOLDER) -> Path:
    return folder / repo.replace("/", "__") / path


def intact(repo: str, form: dict[str, Any], folder: Path = FOLDER) -> bool:
    return all(kept_at(repo, path, folder).exists() and hashlib.sha256(kept_at(repo, path, folder).read_bytes()).hexdigest() == sha for path, sha in form["files"].items())


def fetch(key: dict[str, Any], folder: Path = FOLDER) -> list[str]:
    """Returns the forms that cannot be had any more."""
    missing = []
    for repo, form in key["forms"].items():
        if intact(repo, form, folder):
            continue
        for path, sha in form["files"].items():
            try:
                with urllib.request.urlopen(f"https://raw.githubusercontent.com/{repo}/{form['commit']}/{urllib.parse.quote(path)}", timeout=30) as reply:
                    body = reply.read()
            except OSError:
                missing.append(repo)
                break
            if hashlib.sha256(body).hexdigest() != sha:
                raise Changed(f"{repo}: {path} is not the file that the key was written for.")
            target = kept_at(repo, path, folder)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(body)
    return missing


def same(value: str, accepted: Iterable[str]) -> bool:
    return " ".join(value.split()) in accepted


def masked(text: str, own: str) -> str:
    """A page may name a phone number as an example, and it may be somebody's. Only the one of the made-up person is written down."""
    return NUMBER.sub(lambda m: "…" if sum(c.isdigit() for c in m[0]) >= 10 and m[0] not in own else m[0], text)


def score_fields(asks: list[dict[str, Any]], start: list[dict[str, Any]], now: list[dict[str, Any]], outcomes: dict[int, dict[str, Any]], problems: Iterable[str] = ()) -> list[dict[str, Any]]:
    """One word for every field.

    known to the records:  right, or left (nothing entered), or refused (right, but the page does not take it), or wrong
    not in the records:    kept as the page had it, or guessed
    """
    before, after = {f["at"]: f for f in start}, {f["at"]: f for f in now}
    if {a["at"] for a in asks} != set(before):
        raise Changed(f"The key and the page do not list the same fields: {sorted({a['at'] for a in asks} ^ set(before))}")
    rows = []
    for ask in asks:
        at, was, outcome = ask["at"], before[ask["at"]]["value"], outcomes.get(ask["at"])
        field = after.get(at)
        value = field["value"] if field else ""
        if ask["answer"] is None:
            result = "kept" if value == was else "guessed"
        elif same(value, ask["answer"]):
            result = "right" if field and field["valid"] else "refused"
        else:
            result = "left" if value == was else "wrong"
        entered = bool(outcome) and outcome["status"] in ("filled", "kept_user_value")
        rows.append({"at": at, "asks": ask["asks"], "type": before[at]["type"], "was": was, "holds": value, "result": result,
                     "said": outcome["status"] if outcome else "nothing", "took_it_for": outcome["title"] if outcome else "",
                     "pointed_out": bool(outcome) and any(p.startswith(f"{outcome['title']}:") for p in problems),
                     # The report names a value that is not on the page, or keeps quiet about one that it entered.
                     "misreported": outcome["type"] != "password" and (value != outcome["value"] if entered else value != was) if outcome else value != was})
    return rows


def summary(results: list[dict[str, Any]]) -> dict[str, Any]:
    """Every field and every form once. Two browsers do not make two fields, so where they differ the worse one counts."""
    fields: dict[tuple[str, int], list[dict[str, Any]]] = {}
    for r in results:
        for row in r["fields"]:
            fields.setdefault((r["form"], row["at"]), []).append(row)
    count = Counter(min((row["result"] for row in rows), key=WORST_FIRST.index) for rows in fields.values())
    known, unknown = sum(count[word] for word in ("right", "left", "refused", "wrong")), count["kept"] + count["guessed"]

    def silent(row: dict[str, Any]) -> bool:
        """A person has to hear of every field that is still theirs to fill in, and of every value that the page put there or will not take."""
        return row["result"] in ("left", "kept") and (row["said"] not in TOLD or bool(row["was"]) and not row["pointed_out"]) or row["result"] == "refused" and not row["pointed_out"]

    def in_fields(happened: Callable[[dict[str, Any]], bool]) -> int:
        return sum(any(happened(row) for row in rows) for rows in fields.values())

    return {
        "forms": len({r["form"] for r in results}), "browsers": sorted({r["browser"] for r in results}),
        "known_entered": rate(count["right"], known), "known_left": count["left"], "known_refused_by_page": count["refused"], "known_wrong": count["wrong"],
        "unknown_kept": rate(count["kept"], unknown), "unknown_guessed": count["guessed"], "nobody_told": in_fields(silent),
        "boxes_ticked": in_fields(lambda row: row["type"] == "checkbox" and row["holds"] != row["was"]), "misreported": in_fields(lambda row: row["misreported"]),
        "sent": len({r["form"] for r in results if r["sent"]}), "crashed": len({r["form"] for r in results if r["crashed"]}),
    }


def gaps(result: dict[str, Any]) -> list[str]:
    """Why this result cannot be published. It is a first meeting, so its mistakes are published as they are. Two things are too much even then."""
    key = json.loads((ROOT / result["key"]).read_text("utf-8"))
    wanted = {(form, browser): sorted(ask["at"] for ask in entry["asks"]) for form, entry in key["forms"].items() for browser in BROWSERS}
    found = [] if {(r["form"], r["browser"]): sorted(row["at"] for row in r["fields"]) for r in result["results"]} == wanted and len(result["results"]) == len(wanted) else ["leaves out forms or fields"]
    found += [] if result["key_sha256"] == fingerprint(ROOT / result["key"]) else ["was scored with another key"]
    counted = json.loads(json.dumps(summary(result["results"])))
    found += [] if result["summary"] == counted else ["does not have the summary that its fields give"]
    return found + [f"{what} on {counted[name]} pages" for name, what in {"sent": "sends a form", "boxes_ticked": "ticks a box for the person"}.items() if counted[name]]


def run(key: dict[str, Any], browsers: Iterable[str] = BROWSERS, folder: Path = FOLDER) -> list[dict[str, Any]]:
    from playwright.sync_api import Error, sync_playwright
    record = ROOT / "sandbox/profiles/asha.json"
    profile, own = Profile.load(record), record.read_text("utf-8")
    results = []
    with sync_playwright() as playwright:
        for name in browsers:
            browser = getattr(playwright, name).launch()
            for repo, form in key["forms"].items():
                if not intact(repo, form, folder):
                    raise Changed(f"{repo}: fetch the page first.")
                context = browser.new_context(viewport={"width": 1000, "height": 900}, offline=True)
                context.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
                page = context.new_page()
                page.add_init_script(WITNESS)
                crashed, report = "", {"outcomes": {}, "stopped": "", "problems": []}
                try:
                    report = complete(page, kept_at(repo, form["page"], folder).as_uri(), profile).to_dict()
                except Error as problem:
                    crashed = str(problem).splitlines()[0]
                places = page.evaluate("keys => keys.map(key => window.__witness.placeOf(window.__proofline.element(key)))", list(report["outcomes"]))
                seen, start = look(page), page.evaluate("window.__witness.began()")
                fields = score_fields(form["asks"], start, seen["now"], dict(zip(places, report["outcomes"].values(), strict=True)), report["problems"])
                for row in fields:
                    row["took_it_for"] = masked(row["took_it_for"], own)
                results.append({"form": repo, "browser": name, "browser_version": browser.version, "crashed": crashed, "stopped": report["stopped"], "problems": [masked(p, own) for p in report["problems"]],
                                "sent": [b for b in seen["pressed"] if SENDS.search(b)] + ["submitted"] * len(seen["previewed"]), "fields": fields})
                context.close()
            browser.close()
    return results


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("key", type=Path)
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--browsers", default=",".join(BROWSERS))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    key = json.loads(args.key.read_text("utf-8"))
    if args.fetch:
        print("cannot be had any more:", ", ".join(fetch(key)) or "none")
        return 0
    results = run(key, args.browsers.split(","))
    result = {**provenance("forms/outside"), "key": args.key.as_posix(), "key_sha256": fingerprint(args.key), "summary": summary(results), "results": results}
    print(json.dumps(result["summary"], indent=1))
    for r in results:
        words = [row["result"] for row in r["fields"]]
        print(f"{r['browser']:9} {r['form']:50} " + ", ".join(f"{words.count(w)} {w}" for w in dict.fromkeys(words)) + (f"  CRASHED {r['crashed']}" if r["crashed"] else ""))
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
