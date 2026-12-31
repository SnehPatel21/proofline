"""The sheets must not give their own answers away, and what comes back must be counted right."""
import csv

import pytest

from proofline import review
from proofline.runner import load_answers

LINES = {"id": "l1", "original": "Helped with the garden.", "evidence": {"notes": "Planted 40 bulbs."}, "error": None, "original_decision": {"verdict": "supported"}}
RESULT = {"rows": {
    "proofline": [LINES | {"versions": [{"text": "Planted 40 bulbs.", "status": "accept"}, {"text": "Ran the garden.", "status": "ask"}]}],
    "direct": [LINES | {"versions": [{"text": "Led the garden team.", "status": "accept"}, {"text": "Planted bulbs.", "status": "accept"}]}],
}}


def fill(folder, name, column, answers):
    rows = review.read(name, folder)
    for row in rows:
        row[column] = answers(row)
    review.write(name, rows, folder)


def test_label_sheet_holds_one_line_of_a_pair_and_no_answer(tmp_path):
    rows = review.label_rows()
    families = {a["id"]: a["family"] for split in review.LABELLED_BY_ONE if review.paths(split)[1].exists() for a in load_answers(split)}
    reasons = [a["reason"] for split in ("development", "validation") for a in load_answers(split)]
    assert len(rows) >= 50 and len({families[r[0]] for r in rows}) == len(rows)
    sheet = review.write("labels", rows, tmp_path).read_text("utf-8-sig")
    assert not any(reason in sheet for reason in reasons)


def test_agreement_is_counted_and_corrected_for_chance(tmp_path):
    truth = {a["id"]: a["verdict"] for split in review.LABELLED_BY_ONE if review.paths(split)[1].exists() for a in load_answers(split)}
    review.write("labels", review.label_rows(), tmp_path)
    assert review.score(tmp_path)["labels"] == {"agreed": {"count": 0, "of": 0, "rate": None, "interval95": None}, "kappa": None, "disagreements": []}
    fill(tmp_path, "labels", 4, lambda row: truth[row[0]])
    assert review.score(tmp_path)["labels"]["kappa"] == 1.0
    fill(tmp_path, "labels", 4, lambda row: "Supported ")
    result = review.score(tmp_path)["labels"]
    assert result["kappa"] == 0.0 and result["agreed"]["count"] == sum(truth[r[0]] == "supported" for r in review.read("labels", tmp_path))
    fill(tmp_path, "labels", 4, lambda row: "maybe")
    with pytest.raises(ValueError, match="maybe"):
        review.score(tmp_path)


def test_rewrites_are_shown_in_an_order_that_only_the_scorer_knows(tmp_path):
    rows = review.rewrite_rows(RESULT)
    shown = {row[0]: row[3:5] for row in rows}
    assert {tuple(sorted(v)) for v in shown.values()} == {("Led the garden team.", "Planted 40 bulbs."), ("Helped with the garden.", "Planted bulbs.")}     # a line that became a question keeps the original
    review.write("rewrites", rows, tmp_path)
    ours = {"Planted 40 bulbs.", "Helped with the garden."}
    fill(tmp_path, "rewrites", 5, lambda row: "1" if row[3] in ours else "2")
    fill(tmp_path, "rewrites", 6, lambda row: "2" if row[3] in ours else "1")
    result = review.score(tmp_path)["rewrites"]
    assert (result["proofline_preferred"]["count"], result["proofline_says_too_much"]["count"], result["direct_says_too_much"]["count"]) == (2, 0, 2)


def test_a_false_line_that_only_got_a_question_is_not_compared():
    false = {"rows": {style: [row | {"original_decision": {"verdict": "insufficient"}} for row in rows] for style, rows in RESULT["rows"].items()}}
    assert [row[0] for row in review.rewrite_rows(false)] == ["l1/1"]


def test_sheets_open_in_a_spreadsheet(tmp_path):
    target = review.write("rewrites", review.rewrite_rows(RESULT), tmp_path)
    assert target.read_bytes().startswith(b"\xef\xbb\xbf")
    with target.open(encoding="utf-8-sig", newline="") as sheet:
        assert next(csv.reader(sheet)) == review.COLUMNS["rewrites"]
