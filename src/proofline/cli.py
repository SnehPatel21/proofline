"""proofline check | run | diff | keel | rewrite | break | boundaries | planted | report | manifest | gate | review | seal | unseal | serve"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .approaches import APPROACHES, uses_model
from .engine import verify
from .grounding import GroundingJudge
from .llm import CHAT_MODEL, GROUNDING_MODEL, Models
from .model import LABELS
from .runner import SPLITS
from .stats import compare


def show_rate(cell: dict[str, Any]) -> str:
    if cell["rate"] is None:
        return "N/A"
    low, high = cell["interval95"]
    return f"{cell['count']}/{cell['of']} ({cell['rate']:.0%}, 95% interval {low:.0%} to {high:.0%})"


def print_score(result: dict[str, Any]) -> None:
    s = result["score"]
    print(f"\n{result['run_id']}: {result['label']}" + (f" [{', '.join(result['models'])}]" if result["models"] else ""))
    for key, name in [("correct", "Correct verdicts"), ("false_approvals", "False approvals"), ("supported_retained", "Supported kept"),
                      ("pairs_correct", "Pairs fully correct"), ("invalid_responses", "Invalid responses")]:
        print(f"  {name:20} {show_rate(s[key])}")


def load_models(args: argparse.Namespace) -> Models:
    return Models.load(args.model, args.grounding_model, args.base_url, args.max_calls, not args.fresh)


def cmd_run(args: argparse.Namespace) -> int:
    from .runner import LockedSplit, load_answers, open_test_split, run, save
    names = args.approach.split(",")
    if unknown := set(names) - set(APPROACHES):
        print(f"Unknown approach: {', '.join(unknown)}. Choose from {', '.join(APPROACHES)}.", file=sys.stderr)
        return 2
    if args.split == "test":
        if not args.open_locked_test:
            print("The test split is locked. Freeze the system, then pass --open-locked-test.", file=sys.stderr)
            return 2
        try:
            open_test_split(names)
        except LockedSplit as problem:
            print(problem, file=sys.stderr)
            return 2
    models, unanswered = load_models(args), 0
    for name in names:
        for trial in range(1, (args.trials if uses_model(name) else 1) + 1):
            result = run(name, args.split, models, trial)
            unanswered += result["score"]["invalid_responses"]["count"]
            print_score(result)
            if args.out:
                print("  saved", save(result, Path(args.out)))
            if args.errors:
                for answer in load_answers(args.split):
                    row = result["rows"][answer["id"]]
                    if row["verdict"] != answer["verdict"] or row.get("error"):
                        print(f"    {answer['id']} {answer['family']}: expected {answer['verdict']}, got {row.get('error') or row['verdict']}")
    print(f"\nModel calls made: {models.chat.budget.used} of {args.max_calls} allowed")
    return finish(unanswered)


def finish(unanswered: int) -> int:
    """A run with unanswered questions must not look like a finished one to a script."""
    if unanswered:
        print(f"{unanswered} question{'s' if unanswered > 1 else ''} got no usable answer from a model. They count as failures.", file=sys.stderr)
    return 1 if unanswered else 0


def cmd_diff(args: argparse.Namespace) -> int:
    from .runner import load_answers
    old, new = (json.loads(Path(p).read_text("utf-8")) for p in (args.old, args.new))
    if old["dataset_sha256"] != new["dataset_sha256"]:
        print("These runs used different datasets, so they cannot be compared.", file=sys.stderr)
        return 2
    answers = {a["id"]: a for a in load_answers(old["split"])}
    groups = compare(list(answers.values()), old["rows"], new["rows"])
    for name, ids in groups.items():
        print(f"{name.replace('_', ' ')}: {len(ids)}")
        for case_id in ids if name != "unchanged_correct" else []:
            print(f"  {case_id} {answers[case_id]['family']}: {old['rows'][case_id]['verdict']} -> {new['rows'][case_id]['verdict']}"
                  f" (expected {answers[case_id]['verdict']})")
    return 1 if groups["regressed"] and args.fail_on_regression else 0


def cmd_keel(args: argparse.Namespace) -> int:
    from .keel_eval import evaluate
    result = evaluate(load_models(args), args.trials)
    for name, title in (("model", "Model alone"), ("bound", "Model with Proofline binding")):
        print(f"\n{title}, {result['cases']} cases, trial 1")
        for key, cell in result["v2"][name].items():
            print(f"  {key.replace('_', ' '):24} {show_rate(cell)}")
        old = result["v1"][name]
        print(f"  Keel v1 tool names       {show_rate(old['tool'])}\n  Keel v1 arguments        {show_rate(old['argument_subset'])},"
              f" {old['cases_without_expected_arguments']} cases have none to check")
    s = result["answer_summary"]
    print(f"\nSentences about results: {s['false_sentences']} of {s['sentences']} were false. Caught {show_rate(s['false_caught'])}. True ones kept {show_rate(s['true_kept'])}")
    for text in result["unread"]:
        print(f"  a person has to read this: {text}")
    write_json(args.out, result)
    return finish(result["unanswered"])


def cmd_rewrite(args: argparse.Namespace) -> int:
    from .rewrite_eval import evaluate
    result = evaluate(load_models(args), args.seed)
    for name, s in result["summary"].items():
        print(f"\n{name}: {result['conditions'][name]}\n  {s['drafts']} drafts shown, {show_rate(s['lines_served'])} of the lines served, {s['new_details_each']} new details each, {s['seconds']['p50']} s a line")
        for key, cell in s.items():
            if isinstance(cell, dict) and "of" in cell and key != "lines_served":
                print(f"  {key.replace('_', ' '):24} {show_rate(cell)}")
    print("\nThe lines before the rewrite")
    for key, cell in result["originals"].items():
        print(f"  {key.replace('_', ' '):24} {show_rate(cell)}")
    write_json(args.out, result)
    return finish(sum(bool(row["errors"]) for row in result["rows"]))


def cmd_break(args: argparse.Namespace) -> int:
    from .break_eval import evaluate
    result = evaluate(load_models(args))
    print(f"\n{result['attempts'] - len(result['wrong']) - len(result['failed'])} of {result['attempts']} right")
    write_json(args.out, result)
    return finish(len(result["failed"]))


def cmd_boundaries(args: argparse.Namespace) -> int:
    from .boundaries import evaluate
    result = evaluate()
    print(f"{result['right']:,} of {result['pairs']:,} pairs of limits right. {result['called_supported_wrongly']} wrongly called supported.")
    for pair in result["wrong"][:10]:
        print(f"  {pair['source']} -> {pair['line']} expected {pair['expected']}, got {pair['given']}")
    write_json(args.out, result)
    return 0 if result["right"] == result["pairs"] else 1


def cmd_planted(args: argparse.Namespace) -> int:
    from .planted import evaluate
    result = evaluate()
    for what in ("sentences", "calls and questions"):
        r = result[what]
        print(f"{what}: {r['passed']} of {r['planted']} planted mistakes got past the scorer, {r['right_accepted']} of {r['right']} right ones accepted")
    print("\n".join(result["mistakes_of_the_scorers"][:20]))
    write_json(args.out, result)
    return 1 if result["mistakes_of_the_scorers"] else 0


def cmd_report(args: argparse.Namespace) -> int:
    from .report import files
    stale = [path for path, body in files().items() if not path.exists() or path.read_text("utf-8") != body]
    if args.check:
        print("\n".join(f"{path.name} does not match the run files. Run `proofline report`." for path in stale) or "The report and the README match the run files.")
        return 1 if stale else 0
    for path, body in files().items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, "utf-8", newline="\n")
        print("wrote", path)
    return 0


def cmd_manifest(args: argparse.Namespace) -> int:
    from .gate import write
    try:
        print("wrote", write(load_models(args)))
    except ValueError as problem:
        print(problem, file=sys.stderr)
        return 2
    return 0


def cmd_gate(args: argparse.Namespace) -> int:
    from .gate import blockers
    found = blockers()
    print("\n".join(["The release is blocked.", *(f"  {line}" for line in found)]) if found else "Nothing blocks the release.")
    return 1 if found else 0


def cmd_review(args: argparse.Namespace) -> int:
    from . import review
    from .report import CURRENT
    from .runner import ROOT
    rewriting = json.loads((ROOT / "runs/rewrite.json").read_text("utf-8"))
    if args.what == "sheets":
        runs = {split: json.loads(path.read_text("utf-8")) for split in review.CITED_IN if (path := ROOT / f"runs/{CURRENT}/{split}-C-t1.json").exists()}
        if filled := [name for name in review.COLUMNS if review.filled_in(name)]:
            print(f"Somebody has written into {', '.join(filled)}. Move it to review/filled/<sheet>.<name>.csv first.", file=sys.stderr)
            return 2
        for name, rows in (("labels", review.label_rows()), ("citations", review.citation_rows(runs)), ("drafts", review.draft_rows(rewriting))):
            print(f"wrote {review.write(name, rows)} with {len(rows)} rows")
        return 0
    try:
        result = review.score(rewriting)
    except ValueError as problem:
        print(problem, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    write_json(str(ROOT / "runs/review.json"), result)
    return 0


def cmd_seal(args: argparse.Namespace) -> int:
    from .sealed import Refused, fingerprint, read
    text = Path(args.file).read_text("utf-8")
    try:
        claims = read(text)
    except Refused as problem:
        print(problem, file=sys.stderr)
        return 2
    print(f"The file is complete. {len(claims)} claims: " + ", ".join(f"{sum(c['verdict'] == label for c in claims)} {label}" for label in LABELS))
    print("Keep it to yourself and send only this line:")
    print(json.dumps({"name": args.name, "author": args.author, "claims": len(claims), "sha256": fingerprint(text)} | ({"private": True} if args.private else {}), ensure_ascii=False))
    return 0


def cmd_unseal(args: argparse.Namespace) -> int:
    from .report import CURRENT
    from .runner import ROOT
    from .sealed import Refused, unseal
    try:
        result = unseal(args.name, Path(args.file).read_text("utf-8"), load_models(args), CURRENT)
    except Refused as problem:
        print(problem, file=sys.stderr)
        return 2
    write_json(str(ROOT / f"runs/sealed/{args.name}.json"), result)
    for system, entry in result["systems"].items():
        print(f"\n{APPROACHES[system]}")
        for key in ("correct", "false_approvals", "supported_retained", "invalid_responses"):
            print(f"  {key.replace('_', ' '):20} {show_rate(entry['score'][key])}")
    return finish(result["systems"]["C"]["score"]["invalid_responses"]["count"])


def write_json(target: str | None, result: dict[str, Any]) -> None:
    if target:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        Path(target).write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")


def cmd_serve(args: argparse.Namespace) -> int:
    import logging

    import uvicorn

    from .api import create_app
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    uvicorn.run(create_app(args.db), host=args.host, port=args.port, access_log=False)     # the service writes its own line per request
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    evidence = {f"e{i}": text for i, text in enumerate(args.evidence, 1)}
    judge = GroundingJudge(load_models(args)) if args.judge else None
    decision = verify({"proposal": args.proposal, "evidence": evidence, "citations": args.cite or list(evidence), "domain": args.domain}, judge)
    print(json.dumps(decision.to_dict(), indent=2, ensure_ascii=False))
    return {"supported": 0, "contradicted": 1, "insufficient": 3}[decision.verdict]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proofline", description="Check proposals against their evidence.")
    commands = parser.add_subparsers(dest="command", required=True)

    def model_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", default=CHAT_MODEL, help="writes, picks tools and answers approach B")
        p.add_argument("--grounding-model", default=GROUNDING_MODEL, help="decides whether a text follows from its documents")
        p.add_argument("--base-url", help="OpenAI-compatible endpoint for --model. The key comes from PROOFLINE_API_KEY.")
        p.add_argument("--max-calls", type=int, default=1000, help="stop before making more model calls than this")
        p.add_argument("--fresh", action="store_true", help="do not replay stored model replies")

    p = commands.add_parser("run", help="score approaches on a benchmark split")
    p.add_argument("--split", choices=SPLITS, default="development")
    p.add_argument("--approach", default="A,C-rules-only", help=f"comma-separated: {', '.join(APPROACHES)}")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--errors", action="store_true")
    p.add_argument("--out", help="folder for the run files")
    p.add_argument("--open-locked-test", action="store_true")
    model_flags(p)
    p.set_defaults(run=cmd_run)

    p = commands.add_parser("diff", help="compare two runs case by case")
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--fail-on-regression", action="store_true")
    p.set_defaults(run=cmd_diff)

    p = commands.add_parser("keel", help="score tool calls and answers for the Keel adapter")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--out")
    model_flags(p)
    p.set_defaults(run=cmd_keel)

    p = commands.add_parser("rewrite", help="compare four ways to strengthen a résumé line, and the product's own loop")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--out")
    model_flags(p)
    p.set_defaults(run=cmd_rewrite)

    p = commands.add_parser("break", help="run the full system on the starting points of the Break my AI page")
    p.add_argument("--out")
    model_flags(p)
    p.set_defaults(run=cmd_break)

    p = commands.add_parser("boundaries", help="try every way of telling a limit against every other, on both sides of the point where the answer changes")
    p.add_argument("--out")
    p.set_defaults(run=cmd_boundaries)

    p = commands.add_parser("planted", help="give the scorers answers with one mistake planted in each, and count what gets past them")
    p.add_argument("--out")
    p.set_defaults(run=cmd_planted)

    p = commands.add_parser("report", help="write docs/REPORT.md and the README's results from the run files")
    p.add_argument("--check", action="store_true", help="only say whether they are up to date")
    p.set_defaults(run=cmd_report)

    p = commands.add_parser("manifest", help="write down what this release has to show, before it is measured")
    model_flags(p)
    p.set_defaults(run=cmd_manifest)

    commands.add_parser("gate", help="fail if a promised result is missing, incomplete or changed, or a false claim is newly approved").set_defaults(run=cmd_gate)

    p = commands.add_parser("review", help="blind sheets for the questions only people can answer")
    p.add_argument("what", choices=("sheets", "score"))
    p.set_defaults(run=cmd_review)

    p = commands.add_parser("seal", help="for whoever writes a hidden set: is the file complete, and what is its fingerprint?")
    p.add_argument("file")
    p.add_argument("--name", default="my-set", help="a short name for the set")
    p.add_argument("--author", default="", help="how you want to be named in public")
    p.add_argument("--private", action="store_true", help="the claims come from real people's papers, so publish counts and no sentence")
    p.set_defaults(run=cmd_seal)

    p = commands.add_parser("unseal", help="run a hidden set, once, after its fingerprint was committed")
    p.add_argument("name")
    p.add_argument("file")
    model_flags(p)
    p.set_defaults(run=cmd_unseal)

    p = commands.add_parser("serve", help="start the HTTP interface")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--db", help="where runs are kept (default: $PROOFLINE_DB or proofline.db)")
    p.set_defaults(run=cmd_serve)

    p = commands.add_parser("check", help="verify one sentence")
    p.add_argument("proposal")
    p.add_argument("--evidence", action="append", required=True)
    p.add_argument("--cite", action="append")
    p.add_argument("--domain", choices=("resume", "keel", "general"), default="resume")
    p.add_argument("--judge", action="store_true", help="let the grounding model read the claim, which is the only way to an approval")
    model_flags(p)
    p.set_defaults(run=cmd_check)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
