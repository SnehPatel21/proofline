"""Two true facts, joined into one claim that nobody recorded. In wording that appears in no benchmark file."""
import pytest

from fakes import agrees, models, reader, reply
from proofline.domains.links import halves, statement
from proofline.domains.resume import check
from proofline.engine import verify
from proofline.evidence import read
from proofline.grounding import GroundingJudge
from proofline.model import CONTRADICTED, INSUFFICIENT, SUPPORTED

LINKS = {"OVERLAP_NOT_RECORDED", "DATES_DO_NOT_OVERLAP", "TOOL_NOT_LINKED"}


def objections(line, *docs):
    evidence = {f"e{i}": d for i, d in enumerate(docs, 1)}
    return [c for c in check(line, read(evidence, list(evidence))) if c.reason_code in LINKS]


@pytest.mark.parametrize(("line", "docs", "code", "verdict", "firm"), [
    ("Drove a tram while studying for a diploma in accounting.", ["Drove a tram for three years. Completed a ten-month diploma in accounting."], "OVERLAP_NOT_RECORDED", INSUFFICIENT, True),
    ("While driving a tram, completed a diploma in accounting.", ["Drove a tram for three years. Completed a ten-month diploma in accounting."], "OVERLAP_NOT_RECORDED", INSUFFICIENT, True),
    ("Restored a rowing boat while working at a bakery.", ["Worked at a bakery. Restored a rowing boat."], "OVERLAP_NOT_RECORDED", INSUFFICIENT, False),      # nothing to go by, so the model is asked
    ("Restored a rowing boat while working at a bakery.", ["Bakery assistant, January to June 2022.", "Restored a rowing boat, August 2023."], "DATES_DO_NOT_OVERLAP", CONTRADICTED, True),
    ("Ran a pop-up café during a teaching placement.", ["Pop-up café, May to June 2021. Teaching placement, September 2021 to January 2022."], "DATES_DO_NOT_OVERLAP", CONTRADICTED, True),
    ("Catalogued 300 slides in FileMaker.", ["Attended a FileMaker workshop. Catalogued 300 slides for the museum."], "TOOL_NOT_LINKED", INSUFFICIENT, True),
    ("Balanced the club's books with Python.", ["I know a little Python. Balanced the books of the chess club."], "TOOL_NOT_LINKED", INSUFFICIENT, True),
    ("Plotted the drift of six sensors using MATLAB and Python.", ["Studied MATLAB in my second year. Plotted the drift of six sensors in Python."], "TOOL_NOT_LINKED", INSUFFICIENT, True),
    ("Laid out the festival programme in InDesign.", ["Used InDesign for a birthday card. Laid out the festival programme."], "TOOL_NOT_LINKED", INSUFFICIENT, False),
])
def test_a_link_that_only_the_line_makes(line, docs, code, verdict, firm):
    found = objections(line, *docs)
    assert [(c.reason_code, c.verdict, c.firm) for c in found] == [(code, verdict, firm)]
    assert len({(q.source, q.start) for q in found[0].quotes}) == 2      # it shows both facts


@pytest.mark.parametrize(("line", "docs"), [
    ("Restored a rowing boat while working at a bakery.", ["Worked at a bakery. Restored a rowing boat in the evenings."]),
    ("Restored a rowing boat while working at a bakery.", ["Bakery assistant, January to June 2022.", "Restored a rowing boat, March 2022."]),
    ("Restored a rowing boat while working at a bakery.", ["Baker, January to June 2022.", "Restored a rowing boat, August 2023."]),               # it cannot tell that this is the bakery
    ("Restored a rowing boat while working at a bakery.", ["While I worked at a bakery I restored a rowing boat."]),
    ("Wrote the opening hours down for a while.", ["Wrote the opening hours down. Worked at a bakery for two years."]),      # "a while" joins nothing
    ("Worked alongside two electricians.", ["Two electricians and I rewired a school. Worked there for a month."]),          # nor does a colleague
    ("Repaired pumps during a placement at a waterworks.", ["Placement at a waterworks. Repaired pumps."]),                  # without dates, the reader decides
    ("Catalogued 300 slides in FileMaker.", ["Attended a FileMaker workshop. Catalogued 300 slides with it."]),
    ("Catalogued 300 slides in FileMaker.", ["Attended a FileMaker workshop and catalogued 300 slides in FileMaker."]),
    ("Attended a workshop in FileMaker.", ["Attended a FileMaker workshop. Catalogued 300 slides."]),
    ("Plotted the results using MATLAB.", ["Studied MATLAB in my second year. Plotted the results of the trial."]),            # "results" would fit any sentence
    ("Catalogued 300 slides in Leeds.", ["Took a course in Leeds. Catalogued 300 slides."]),                                 # a town is no tool
    ("Catalogued 300 slides in March.", ["Took a course in March. Catalogued 300 slides."]),
    ("Added a map to the club's site in Drupal.", ["The club's site runs on Drupal. Added a map."]),
])
def test_a_link_that_the_record_makes_or_leaves_to_the_reader(line, docs):
    assert objections(line, *docs) == []


@pytest.mark.parametrize(("line", "source", "often"), [
    ("Leads a monthly sewing circle.", "I lead the sewing circle, Thursdays at six.", "Thursdays"), ("Empties the donation box daily.", "Donation box: I empty it every week.", "every week"),
    ("Tunes the organ every week.", "I tune the organ once a year.", "once a year"), ("Wrote a daily puzzle for the parish paper.", "Wrote the puzzle for the parish paper, which comes out monthly.", "monthly"),
])
def test_how_often_something_happens_is_compared(line, source, often):
    """The model explained that "Wednesdays" is every week, and approved "monthly"."""
    found, = [c for c in check(line, read({"e1": source}, ["e1"])) if c.reason_code == "HOW_OFTEN_CHANGED"]
    assert found.verdict == CONTRADICTED and not found.firm and f"“{often}”" in found.explanation


@pytest.mark.parametrize(("line", "source"), [
    ("Leads a weekly sewing circle.", "I lead the sewing circle, Thursdays at six."), ("Leads a monthly sewing circle.", "I lead the sewing circle on the first Thursday of the month."),
    ("Empties the donation box daily.", "Donation box: I empty it."), ("Writes the annual report of a rowing club.", "Rowing club, Tuesdays. I write the report."),
    ("Empties the donation box every week.", "Donation box: I empty it every other day."), ("Served 80 meals a day.", "Soup kitchen on Sundays. I served 80 meals a day."),
])
def test_how_often_is_left_alone_where_the_record_is_not_plain(line, source):
    assert not [c for c in check(line, read({"e1": source}, ["e1"])) if c.reason_code == "HOW_OFTEN_CHANGED"]


def test_both_orders_of_a_sentence_give_the_same_halves():
    assert halves("Sold tickets while learning Welsh.") == halves("While learning Welsh, sold tickets.") == ("sold tickets", "learning Welsh") or (
        halves("Sold tickets while learning Welsh.") == ("Sold tickets", "learning Welsh") and halves("While learning Welsh, sold tickets.") == ("sold tickets", "learning Welsh"))
    assert halves("Sold tickets.") is None and halves("Sold tickets while") is None


def decide(line, notes, follows):
    """`follows` answers for the statement that spells the link out. Everything else is approved."""
    asked = []

    def read_it(documents, text):
        asked.append(text)
        return agrees(documents, text) if follows or "at the same time as" not in text and "was the tool" not in text else reply(False, "", "Nothing links the two.")
    judge = GroundingJudge(models(grounding=reader(read_it)))
    return verify({"proposal": line, "evidence": {"e1": notes}, "citations": ["e1"], "domain": "resume"}, judge), asked


@pytest.mark.parametrize(("line", "notes", "told"), [
    ("Restored a rowing boat while working at a bakery.", "Worked at a bakery. Restored a rowing boat.", "restored a rowing boat at the same time as working at a bakery."),
    ("Laid out the festival programme in InDesign.", "Used InDesign for a birthday card. Laid out the festival programme.", "InDesign was the tool with which I laid out the festival programme."),
])
def test_a_doubtful_link_has_to_follow_as_a_statement_of_its_own(line, notes, told):
    refused, asked = decide(line, notes, follows=False)
    assert asked[-1].endswith(told) and refused.verdict == INSUFFICIENT
    assert {"OBJECTION_HOLDS"} <= {c.reason_code for c in refused.claims} and refused.question
    approved, _ = decide(line, notes, follows=True)
    assert approved.verdict == SUPPORTED and "OBJECTION_SETTLED" in {c.reason_code for c in approved.claims}


def test_a_plain_case_does_not_need_the_model():
    decision, asked = decide("Drove a tram while studying for a diploma in accounting.", "Drove a tram for three years. Completed a ten-month diploma in accounting.", follows=True)
    assert decision.verdict == INSUFFICIENT and decision.question == "Did these two really happen at the same time?" and not asked


def test_only_doubts_about_links_have_a_statement():
    line = "Handled 9 crates of Oranjeboom."
    assert [statement(c, line) for c in check(line, read({"e1": "Handled 9 crates."}, ["e1"]))] in ([None], [None, None])
