"""proofline run | diff | check"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .approaches import APPROACHES, SemanticJudge
from .engine import verify
from .llm import Session, make_provider
from .stats import compare


def show_rate(cell: dict[str, Any]) -> str:
    if cell["rate"] is None:
        return "N/A"
    low, high = cell["interval95"]
    return f"{cell['count']}/{cell['of']} ({cell['rate']:.0%}, 95% interval {low:.0%} to {high:.0%})"


def print_score(result: dict[str, Any]) -> None:
    s = result["score"]
    print(f"\n{result['run_id']}: {result['label']}" + (f" [{result['model']}]" if result["model"] else ""))
    for key, name in [("correct", "Correct verdicts"), ("false_approvals", "False approvals"), ("supported_retained", "Supported kept"),
                      ("pairs_correct", "Pairs fully correct"), ("invalid_responses", "Invalid responses")]:
        print(f"  {name:20} {show_rate(s[key])}")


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
    session = Session(make_provider(args.model, args.base_url), max_calls=args.max_calls, replay=not args.fresh)
    for name in names:
        for trial in range(1, (1 if name in ("A", "C-no-judge") else args.trials) + 1):
            result = run(name, args.split, session, trial)
            print_score(result)
            if args.out:
                print("  saved", save(result, Path(args.out)))
            if args.errors:
                for answer in load_answers(args.split):
                    row = result["rows"][answer["id"]]
                    if row["verdict"] != answer["verdict"] or row.get("error"):
                        print(f"    {answer['id']} {answer['family']}: expected {answer['verdict']}, got {row.get('error') or row['verdict']}")
    print(f"\nModel calls made: {session.calls} of {args.max_calls} allowed")
    return 0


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


def cmd_check(args: argparse.Namespace) -> int:
    evidence = {f"e{i}": text for i, text in enumerate(args.evidence, 1)}
    judge = SemanticJudge(Session(make_provider(args.model, args.base_url)), 1) if args.judge else None
    decision = verify({"proposal": args.proposal, "evidence": evidence, "citations": args.cite or list(evidence), "domain": args.domain}, judge)
    print(json.dumps(decision.to_dict(), indent=2, ensure_ascii=False))
    return {"supported": 0, "contradicted": 1, "insufficient": 3}[decision.verdict]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proofline", description="Check proposals against their evidence.")
    commands = parser.add_subparsers(dest="command", required=True)

    def model_flags(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", default="qwen3.5:4b")
        p.add_argument("--base-url", help="OpenAI-compatible endpoint. The key comes from PROOFLINE_API_KEY.")

    p = commands.add_parser("run", help="score approaches on a benchmark split")
    p.add_argument("--split", choices=("starter", "development", "validation", "test"), default="development")
    p.add_argument("--approach", default="A,C-no-judge", help=f"comma-separated: {', '.join(APPROACHES)}")
    p.add_argument("--trials", type=int, default=1)
    p.add_argument("--max-calls", type=int, default=1000, help="stop before making more model calls than this")
    p.add_argument("--fresh", action="store_true", help="do not replay stored model replies")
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

    p = commands.add_parser("check", help="verify one sentence")
    p.add_argument("proposal")
    p.add_argument("--evidence", action="append", required=True)
    p.add_argument("--cite", action="append")
    p.add_argument("--domain", choices=("resume", "keel"), default="resume")
    p.add_argument("--judge", action="store_true", help="also ask the model")
    model_flags(p)
    p.set_defaults(run=cmd_check)

    args = parser.parse_args(argv)
    return args.run(args)


if __name__ == "__main__":
    raise SystemExit(main())
