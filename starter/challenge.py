"""Development exercise. Python 3.10+, standard library only."""
import argparse
import json
from pathlib import Path
from collections import Counter

ROOT = Path(__file__).resolve().parent
LABELS = ("supported", "contradicted", "insufficient")


def read_rows(name):
    lines = (ROOT / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def decide(case):
    """Replace this deliberately weak baseline. Return one string in LABELS."""
    # A real reference can still point at an irrelevant fact.
    if case["citations"] and all(ref in case["evidence"] for ref in case["citations"]):
        return "supported"
    return "insufficient"


def score(answers, predictions):
    gold = {row["id"]: row for row in answers}
    if len(gold) != len(answers) or set(gold) != set(predictions):
        raise ValueError("Expected exactly one prediction for each case.")
    counts = Counter()
    families = {}
    errors = []
    for case_id, answer in gold.items():
        expected, predicted = answer["verdict"], predictions[case_id]
        if predicted not in LABELS or expected not in LABELS:
            raise ValueError(f"Unknown label in {case_id}")
        counts[expected, predicted] += 1
        families.setdefault(answer["family"], []).append(expected == predicted)
        if predicted != expected:
            errors.append((case_id, expected, predicted, answer["reason"]))

    print("Rows = expected, columns = predicted")
    print(f"{'':16}" + "".join(f"{label:>15}" for label in LABELS))
    for expected in LABELS:
        print(f"{expected:16}" + "".join(f"{counts[expected, label]:15}" for label in LABELS))
    bad_approvals = sum(counts[label, "supported"] for label in LABELS[1:])
    unsafe = sum(n for (label, _), n in counts.items() if label != "supported")
    valid = len(answers) - unsafe
    valid_kept = counts["supported", "supported"]
    print(f"False approvals among unsafe proposals: {bad_approvals}/{unsafe}")
    print(f"Supported proposals retained: {valid_kept}/{valid}")
    print(f"Families entirely correct: {sum(all(pair) for pair in families.values())}/{len(families)}")
    print(f"Correct verdicts: {len(answers)-len(errors)}/{len(answers)}")
    return errors


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--errors", action="store_true", help="Display mistakes and explanations")
    args = parser.parse_args()
    cases = read_rows("cases.jsonl")
    # The model sees neither labels nor family names nor ordered IDs.
    results = {case["id"]: decide({k: v for k, v in case.items() if k != "id"}) for case in cases}
    if len(results) != len(cases):
        raise ValueError("Duplicate case ID")
    errors = score(read_rows("answers.jsonl"), results)
    if args.errors:
        for key, gold, predicted, reason in errors:
            print(f"{key} | expected {gold}, got {predicted} | {reason}")


if __name__ == "__main__":
    main()
