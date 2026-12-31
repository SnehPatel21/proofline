"""The sheets must not give their own answers away, and what comes back must be counted right."""
import csv
import json

import pytest

from proofline import review
from proofline.runner import load_answers

PASSES, FAILS = {"verdict": "supported"}, {"verdict": "insufficient"}


def draft(name, by, typed=PASSES, full=PASSES):
    return {"id": f"d-{name}", "text": f"Line {name}.", "by": by} | ({"typed": typed, "full": full} if by != ["loop"] else {})


RESULT = {"rows": [
    {"id": "l1", "line": "Helped with the garden.", "evidence": {"notes": "Planted 40 bulbs."}, "drafts": [draft("a", ["A"], FAILS, FAILS), draft("b", ["A", "B"]), draft("c", ["B"], PASSES, FAILS), draft("d", ["loop"]), draft("e", ["B"], FAILS, FAILS)]},
    {"id": "l2", "line": "Cooked.", "evidence": {"notes": "Cooked for 30."}, "drafts": [draft("f", ["A"]), draft("g", ["B"], FAILS, FAILS)]},
]}


def sheet(folder, name, rows, reader):
    """The copy that this reader sent back."""
    return review.write(f"{name}.{reader}", rows, folder / "filled")


def filled(rows, column, answer):
    return [[*row[:column], answer(row), *row[column + 1:]] for row in rows]


def test_label_sheet_holds_one_line_of_a_pair_and_no_answer(tmp_path):
    rows = review.label_rows()
    families = {a["id"]: a["family"] for split in review.LABELLED_BY_ONE if review.paths(split)[1].exists() for a in load_answers(split)}
    reasons = [a["reason"] for split in ("development", "validation") for a in load_answers(split)]
    assert len(rows) >= 100 and len({families[r[0]] for r in rows}) == len(rows)
    text = review.write("labels", rows, tmp_path).read_text("utf-8-sig")
    assert not any(reason in text for reason in reasons)


def test_agreement_is_counted_for_each_reader_and_corrected_for_chance(tmp_path):
    truth = {a["id"]: a["verdict"] for split in review.LABELLED_BY_ONE if review.paths(split)[1].exists() for a in load_answers(split)}
    rows = review.label_rows()
    assert review.score_labels(tmp_path) == {"checked_by_people": 0, "readers": {}, "between_readers": {}}
    sheet(tmp_path, "labels", filled(rows, 4, lambda row: truth[row[0]]), "ann")
    sheet(tmp_path, "labels", filled(rows, 4, lambda row: "Supported "), "bob")
    sheet(tmp_path, "labels", filled(rows, 4, lambda row: truth[row[0]]), "ai-reader")
    result = review.score_labels(tmp_path)
    assert result["readers"]["ann"]["kappa"] == 1.0 and result["readers"]["ann"]["person"] and not result["readers"]["ai-reader"]["person"]
    assert result["readers"]["bob"]["kappa"] == 0.0 and result["readers"]["bob"]["agreed"]["count"] == sum(truth[r[0]] == "supported" for r in rows)
    assert result["checked_by_people"] == len(rows) and result["between_readers"]["ann and bob"]["agreed"] == result["readers"]["bob"]["agreed"]
    sheet(tmp_path, "labels", filled(rows, 4, lambda row: "maybe"), "bob")
    with pytest.raises(ValueError, match="bob.*maybe"):
        review.score_labels(tmp_path)


def test_a_machine_that_reads_a_sheet_is_not_counted_as_a_person(tmp_path):
    sheet(tmp_path, "labels", filled(review.label_rows(), 4, lambda row: "supported"), "ai-reader")
    assert review.score_labels(tmp_path)["checked_by_people"] == 0


def test_the_sheet_of_drafts_does_not_say_where_one_came_from(tmp_path):
    rows = review.draft_rows(RESULT)
    assert {row[0] for row in rows} == {f"d-{x}" for x in "abcdefg"}
    assert [row[1] for row in rows] == sorted((row[1] for row in rows), key=[row[1] for row in rows].index)          # the drafts of one line stand together
    text = review.write("drafts", rows, tmp_path).read_text("utf-8-sig")
    assert not any(word in text.split("\n", 1)[1] for word in ("loop", "typed", "supported", "insufficient", "A,", "B,"))
    assert not review.filled_in("drafts", tmp_path)
    review.write("drafts", filled(rows, 9, lambda row: "?"), tmp_path)
    assert review.filled_in("drafts", tmp_path)


def test_judgements_go_back_to_where_each_draft_came_from(tmp_path):
    rows = review.draft_rows(RESULT)
    truth = {"d-a": "no", "d-b": "yes", "d-c": "no", "d-d": "yes", "d-e": "yes", "d-f": "yes", "d-g": "no"}
    rows = filled(filled(rows, 4, lambda row: truth[row[0]]), 8, lambda row: "5" if row[0] == "d-b" else "1")
    sheet(tmp_path, "drafts", rows, "ann")
    result = review.score_drafts(RESULT, tmp_path)["readers"]["ann"]
    seen = {name: (c["backed"]["count"], c["backed"]["of"], c["lines_with_a_backed_draft"]["count"], c["would_send"]) for name, c in result["by_condition"].items()}
    assert seen == {"A": (2, 3, 2, 2.33), "B": (2, 4, 1, 2.0), "C": (1, 2, 1, 3.0), "D": (1, 1, 1, 5.0), "loop": (1, 1, 1, 1.0)}
    assert result["read"] == 7 and result["by_condition"]["A"]["reads_well"] is None


def test_two_readers_are_compared_on_what_both_have_read(tmp_path):
    rows = review.draft_rows(RESULT)
    sheet(tmp_path, "drafts", filled(rows, 4, lambda row: "yes"), "ann")
    sheet(tmp_path, "drafts", filled(rows[:4], 4, lambda row: "yes" if row[0] in ("d-a", "d-b") else "no"), "bob")
    both = review.score_drafts(RESULT, tmp_path)["between_readers"]["ann and bob"]["agreed"]
    assert both["of"] == 4 and both["count"] == sum(row[0] in ("d-a", "d-b") for row in rows[:4])


def test_a_mark_outside_the_scale_is_refused(tmp_path):
    sheet(tmp_path, "drafts", filled(filled(review.draft_rows(RESULT), 4, lambda row: "yes"), 6, lambda row: "7"), "ann")
    with pytest.raises(ValueError, match="drafts by ann.*7"):
        review.score_drafts(RESULT, tmp_path)


def test_without_readers_the_result_says_so(tmp_path):
    assert json.loads(json.dumps(review.score(RESULT, tmp_path)))["drafts"] == {"readers": {}, "between_readers": {}}


def test_sheets_open_in_a_spreadsheet(tmp_path):
    target = review.write("drafts", review.draft_rows(RESULT), tmp_path)
    assert target.read_bytes().startswith(b"\xef\xbb\xbf")
    with target.open(encoding="utf-8-sig", newline="") as opened:
        assert next(csv.reader(opened)) == review.COLUMNS["drafts"]
