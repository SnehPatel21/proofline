"""A line is cut into its claims, and every claim can be judged by itself. None of these lines is in the benchmark."""
import pytest

from fakes import agrees, models, reader, reply
from proofline.domains.parts import parts
from proofline.domains.resume import check
from proofline.engine import Options, verify
from proofline.evidence import read
from proofline.grounding import GroundingJudge
from proofline.model import INSUFFICIENT, SUPPORTED


@pytest.mark.parametrize(("line", "claims"), [
    ("As a volunteer, taught 14 pupils and ran the library.", ["As a volunteer, I taught 14 pupils", "I ran the library."]),
    ("During a gap year, picked fruit in Kent, worked in a hostel and learned to drive.", ["During a gap year, I picked fruit in Kent", "I worked in a hostel", "I learned to drive."]),
    ("Waiter who also teaches salsa and runs a film club.", ["I was a waiter", "I also teach salsa", "I run a film club."]),
    ("Cut the waiting time from 30 minutes to 12 and the error rate from 5% to 2%.", ["I cut the waiting time from 30 minutes to 12", "I cut the error rate from 5% to 2%."]),
    ("Led a team of five and was promoted to shift lead after a year.", ["I led a team of five", "I was promoted to shift lead after a year."]),
    ("Speaks French and Spanish and holds a forklift licence.", ["I speak French and Spanish", "I hold a forklift licence."]),
    ("With two friends, built a raft and won the village race.", ["With two friends, I built a raft", "I won the village race."]),
    ("Usher at the opera, checking tickets and guiding 200 guests to their seats.", ["I was an usher at the opera", "I checked tickets", "I guided 200 guests to their seats."]),
    ("Wrote the parser in Rust and the search page in Vue.", ["I wrote the parser in Rust", "I wrote the search page in Vue."]),
    ("Repainted the village hall and now runs the ticket desk.", ["I repainted the village hall", "I now run the ticket desk."]),
    ("Took over the choir's archive and still takes care of the scores.", ["I took over the choir's archive", "I still take care of the scores."]),
    ("Sunday organist who also writes the parish news.", ["I was a Sunday organist", "I also write the parish news."]),
    ("Set up the tent and the stage lights.", ["I set up the tent", "I set up the stage lights."]),
    ("Museum guard showing the way to 300 visitors and laying out the leaflets.", ["I was a museum guard showing the way to 300 visitors", "I laid out the leaflets."]),
])
def test_each_claim_becomes_a_sentence_of_its_own(line, claims):
    assert [p.text for p in parts(line)] == claims


@pytest.mark.parametrize("line", [
    "Ran the shop for two and a half years and a stall at the fair.",                       # it is not plain what the second half belongs to
    "Built a tool that reads delivery notes and sent reminders to 12 drivers.",             # the tool may have sent them
    "Cook and cleaner at a hostel.",
    "Scanner reading the labels of 40 boxes and sorting the parcels.",                      # a scanner is no person
    "Organised a jumble sale that raised £1,150 and a quiz that raised £300.",
    "Wrote reports for the manager and the board.",                                          # another reader, not another thing that was written
    "Worked between 5 and 10 hours a week.",
    "Supported the chef who planned the menu.",
    "Published an app tested on Android and built by three students.",
    "Tutor for two pupils, one of whom raised her maths mark from a 4 to a 2.",
])
def test_a_line_is_left_whole_where_no_new_claim_plainly_begins(line):
    assert len(parts(line)) == 1


@pytest.mark.parametrize(("line", "said", "claims"), [
    ("Looked after the counter, the stock room and the deliveries.", "Garden centre. Counter, stock room, deliveries.", ["I looked after the counter, the stock room and the deliveries."]),
    ("Looked after the counter, the stock room and the accounts.", "Garden centre. Counter, stock room, deliveries.", ["I looked after the counter and the stock room", "I looked after the accounts."]),
    ("Painted the backdrop and the masks.", "I painted the backdrop. The masks are Tom's.", ["I painted the backdrop", "I painted the masks."]),
    ("Painted the backdrop and the masks.", "Masks and backdrop painted by me.", ["I painted the backdrop and the masks."]),
])
def test_what_the_notes_name_in_one_breath_stays_together(line, said, claims):
    assert [p.text for p in parts(line, said)] == claims


def test_a_claim_that_points_back_keeps_the_one_before_it():
    assert [p.text for p in parts("Drew the evacuation plan and presented it to the fire brigade.")] == [
        "I drew the evacuation plan", "I drew the evacuation plan. I presented it to the fire brigade."]
    assert [p.text for p in parts("Took over a bee colony, grew it from one hive to four.")] == ["I took over a bee colony", "I took over a bee colony. I grew it from one hive to four."]


@pytest.mark.parametrize(("line", "last"), [
    ("Trained two waiters and planned their shifts.", "I trained two waiters. I planned their shifts."),
    ("Checked tickets and showed 200 guests to their seats.", "I showed 200 guests to their seats."),          # their own seats, so nothing before it is needed
])
def test_a_pronoun_that_is_explained_in_its_own_claim_points_nowhere(line, last):
    assert parts(line)[-1].text == last


def test_every_claim_knows_where_it_stands():
    line = "Swept the yard, fed the goats and mended two gates."
    assert [line[p.start:p.end] for p in parts(line)] == ["Swept the yard", "fed the goats", "mended two gates."]
    assert parts("") == []


# --- the engine reads an approved line once more, claim by claim ---

LINE = "Swept the yard, fed the goats and mended two gates."
NOTES = "I swept the yard and fed the goats. Two gates were broken. The smith came on Friday."


def judged(line, notes, refuses, options=None):
    """The model approves everything but the texts for which `refuses` is true. Returns the decision and what the model was asked to read."""
    asked = []

    def answers(documents, text):
        asked.append(text)
        return reply(False, notes, "The notes only say that they were broken.") if refuses(text) else agrees(documents, text)
    judge = GroundingJudge(models(grounding=reader(answers)))
    return verify({"proposal": line, "evidence": {"e1": notes}, "citations": ["e1"], "domain": "resume"}, judge, options), asked


def test_one_false_claim_stops_a_line_that_passed_as_a_whole():
    decision, asked = judged(LINE, NOTES, lambda text: text == "I mended two gates.")
    [stopped] = [c for c in decision.claims if c.verdict != SUPPORTED]
    assert decision.verdict == INSUFFICIENT and LINE[stopped.start:stopped.end] == stopped.text == "mended two gates."
    assert asked == ["I swept the yard, fed the goats and mended two gates.", "I swept the yard", "I fed the goats", "I mended two gates."]


def test_without_that_step_the_line_would_have_passed():
    decision, asked = judged(LINE, NOTES, lambda text: text == "I mended two gates.", Options(parts=False))
    assert decision.verdict == SUPPORTED and len(asked) == 1


def test_a_refused_line_is_not_read_again():
    decision, asked = judged(LINE, NOTES, lambda text: "yard" in text)
    assert decision.verdict != SUPPORTED and len(asked) == 1


def test_every_claim_brings_its_own_quotes():
    decision, _ = judged("Swept the yard and fed the goats.", "I swept the yard and fed the goats.", lambda text: False)
    grounded = [c for c in decision.claims if c.reason_code == "GROUNDED"]
    assert decision.verdict == SUPPORTED and [c.text for c in grounded] == ["Swept the yard and fed the goats.", "Swept the yard", "fed the goats."]
    assert all(c.quotes for c in grounded)


def test_somebody_else_named_for_one_part_stops_the_line():
    notes = "Four of us. I wrote the parser, Olga wrote the search page and Tim did the server."
    line = "Wrote the parser and the search page for an archive tool."
    [doubt] = [c for c in check(line, read({"e1": notes}, ["e1"])) if c.reason_code == "ROLE_BELONGS_TO_ANOTHER"]
    assert "the search page" in doubt.explanation and not doubt.firm
    decision, asked = judged(line, notes, lambda text: text.startswith("I wrote the search page"))
    assert decision.verdict != SUPPORTED and any(text.startswith("I wrote the search page") for text in asked)


def test_nobody_named_is_only_forgiven_where_the_notes_name_nobody_for_it():
    """"Someone mended two gates" may be true and say nothing about the applicant. The first version of this test found that the smith's work passed."""
    def refuses(text):
        return text.startswith("I mended two gates")
    decision, asked = judged("Fed the goats and mended two gates.", "I fed the goats. The smith mended two gates.", refuses)
    assert decision.verdict != SUPPORTED and not any(text.startswith("Someone") for text in asked)
    decision, asked = judged("Fed the goats and mended two gates.", "Olga fed the hens. Fed the goats, two gates mended.", refuses)
    assert "Someone mended two gates." in asked and decision.verdict == SUPPORTED


def test_plant_and_general_statements_are_read_whole():
    for domain in ("general", "keel"):
        asked = []

        def answers(documents, text, asked=asked):
            asked.append(text)
            return agrees(documents, text)
        verify({"proposal": "The pump was stopped and the filter was changed.", "evidence": {"e1": "The pump was stopped and the filter was changed."}, "citations": ["e1"], "domain": domain},
               GroundingJudge(models(grounding=reader(answers))))
        assert len(asked) == 1
