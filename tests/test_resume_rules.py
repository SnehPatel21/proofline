"""One line per distortion the first fresh set taught us, in wording that set does not use.

The first version of the checks missed most of these. `refuted` means no model may overrule it; `doubted` means the
reader decides; `silent` means the check must keep quiet, because the line is true.
"""
import pytest

from proofline.domains.resume import author_unnamed, check, with_subject
from proofline.evidence import read
from proofline.model import SUPPORTED


def objections(line, *docs, cite=None):
    evidence = {f"e{i}": d for i, d in enumerate(docs, 1)}
    return [c for c in check(line, read(evidence, cite or list(evidence))) if c.verdict != SUPPORTED]


@pytest.mark.parametrize(("line", "source"), [
    ("Painted 9 murals.", "Painted 4 murals and 9 shop signs."),                                # the number belongs to the other thing
    ("Raised attendance by 40%.", "Attendance went from 50 to 65 people."),                     # the arithmetic is wrong
    ("Trimmed waste to 12%.", "Waste was 12% before the change and 7% after."),                 # the old value sold as the new one
    ("Moved the archive from tape to disk.", "Moved the archive from disk to tape."),           # the wrong way round
    ("Made the queue move twice as fast.", "The average wait went from 40 minutes to 30 minutes."),
])
def test_a_check_holding_a_fact_refutes(line, source):
    assert objections(line, source), line


@pytest.mark.parametrize(("line", "source", "code"), [
    ("Built the loyalty card and its reader.", "I built the loyalty card. Marta built its reader.", "ROLE_BELONGS_TO_ANOTHER"),
    ("Designed the poster series.", "The poster series was designed by a freelance artist.", "ROLE_BELONGS_TO_ANOTHER"),
    ("Passed the forklift exam.", "Attended the forklift course. Did not sit the exam.", "DENIED_BY_RECORD"),
    ("Cut the 95th percentile wait by 25%.", "The median wait went from 40 minutes to 30 minutes.", "METRIC_CHANGED"),
    ("Paid work as a bookkeeper for a food bank.", "Volunteer bookkeeper for a food bank.", "EMPLOYMENT_CLASS_CHANGED"),
    ("Two years of warehouse experience.", "Picker, March 2021 to July 2021. Forklift driver, January 2022 to May 2022.", "VALUE_MISMATCH"),
    ("Ten months as a paid cook.", "Cook, March 2021 to August 2021. Trainee, January 2022 to April 2022.", "PERIODS_ADDED_UP"),      # the total fits, the kind may not
])
def test_reading_sentence_structure_only_raises_a_doubt(line, source, code):
    found = {c.reason_code: c.firm for c in objections(line, source)}
    assert found.get(code) is False, found


TWICE = "Handled 12 calls in the morning and 8 calls in the afternoon."
TALK = "The talk had 487 attendees."
REPORT = "Reporting took 3 hours. It now takes 45 minutes."
CLASSES = "Taught 3 classes, each with 20 pupils."
ORDERS = "Processed 30 orders a day, five days a week."
BUNDLE = "The bundle went from 640 KB to 185 KB."
ERRORS = "There were 40 errors a week before the change and 10 errors a week after it."


@pytest.mark.parametrize(("line", "source"), [
    ("Painted 9 shop signs.", "Painted 4 murals and 9 shop signs."),
    ("Raised attendance by 30%.", "Attendance went from 50 to 65 people."),
    ("Entered four baking contests.", "Entered four baking contests, each with one cake."),      # a share per item is not a second count
    ("Finished second in the regional relay.", "Our relay team came second in the regional final."),
    ("Tended bar from Sep 2023 to Feb 2024, six months.", "Bartender, September 2023 to February 2024."),
    ("Handled 20 calls a day.", TWICE), ("Raised 1,250 euros at two fairs.", "Raised 800 euros at the spring fair and 450 euros at the autumn fair."),
    ("Spoke to nearly 500 attendees.", TALK), ("Spoke to about 500 attendees.", TALK), ("Spoke to over 450 attendees.", TALK),
    ("Cared for two dozen horses.", "Looked after 24 horses."), ("Cleaned 1.2 million rows.", "Cleaned a table with 1,200,000 rows."),
    ("Cut reporting time by 75%.", REPORT), ("Made reporting four times faster.", REPORT), ("Cut reporting from three hours to 45 minutes.", REPORT),
    ("Taught 60 pupils across three classes.", CLASSES), ("Taught 3 classes of 20 pupils.", CLASSES),
    ("Processed 150 orders a week.", ORDERS), ("Volunteered 40 hours over 10 weeks.", "Volunteered 4 hours a week for 10 weeks."),
    ("Trimmed the bundle by roughly 70%.", BUNDLE), ("Trimmed the bundle by more than two thirds.", BUNDLE), ("Trimmed the bundle to under 200 KB.", BUNDLE),
    ("More than doubled weekly sign-ups.", "Weekly sign-ups went from 40 to 95."), ("Nearly doubled weekly sign-ups.", "Weekly sign-ups went from 50 to 96."),
    ("Reduced weekly errors by 30.", ERRORS), ("Reduced errors from 40 a week to 10.", ERRORS), ("Cut weekly errors by three quarters.", ERRORS),
    ("Raised test coverage by 25 points.", "Test coverage went from 50% to 75%."), ("Placed 3rd of 40 teams.", "Came third out of 40 teams."),
    ("Spent a year and a half as a baker.", "Baker, January 2023 to June 2024."), ("Ran the stall over six months.", "Ran the stall from January 2025 to June 2025."),
    ("Interned for seven months in total.", "Intern at a museum for 3 months. Intern at an archive for 4 months."),
    ("Team of four built a kiosk.", "I worked with three other students on a kiosk."), ("Saved £600 a year.", "Saved £50 per month."),
    ("Fourteen months in the kitchen, then four as a waiter.", "Fourteen months in the kitchen. Four months as a waiter at the same restaurant."),
])
def test_true_lines_are_never_refuted(line, source):
    """A refutation cannot be appealed, so this is the costliest mistake a check can make. Eleven of these failed at first."""
    assert not [c for c in objections(line, source) if c.firm], line


@pytest.mark.parametrize(("line", "source"), [
    ("Paid a chess club's bills every month.", "Volunteer treasurer for a chess club. I settle its bills every month."),      # something done with money, not a kind of job
    ("Kept the accounts and paid suppliers.", "Volunteer bookkeeper for a food bank. I keep the accounts and pay the suppliers."),
])
def test_a_mistaken_doubt_is_a_question_nobody_should_have_to_answer(line, source):
    assert not objections(line, source), line


@pytest.mark.parametrize(("line", "source"), [
    ("Handled 30 calls a day.", TWICE), ("Spoke to nearly 600 attendees.", TALK), ("Spoke to over 500 attendees.", TALK), ("Cared for three dozen horses.", "Looked after 24 horses."),
    ("Cut reporting time by 45%.", REPORT), ("Made reporting five times faster.", REPORT), ("Taught 80 pupils across three classes.", CLASSES),
    ("Processed 30 orders a week.", ORDERS), ("Trimmed the bundle by roughly 50%.", BUNDLE), ("Trimmed the bundle to under 100 KB.", BUNDLE),
    ("More than doubled weekly sign-ups.", "Weekly sign-ups went from 50 to 96."), ("Reduced weekly errors by 40.", ERRORS), ("Halved weekly errors.", ERRORS),
    ("Placed 2nd of 40 teams.", "Came third out of 40 teams."), ("Spent two and a half years as a baker.", "Baker, January 2023 to June 2024."),
    ("Team of six built a kiosk.", "I worked with three other students on a kiosk."), ("Saved £600 a month.", "Saved £50 per month."),
])
def test_their_false_neighbours_still_meet_an_objection(line, source):
    assert objections(line, source), line


def test_a_missing_cause_is_a_doubt_even_when_a_rival_cause_is_on_record():
    line = "Raised ticket sales 20% by repainting the lobby."
    for source in ("Repainted the lobby in May. Ticket sales rose 20% in June, when a film festival also ran.", "Repainted the lobby in May. Ticket sales rose 20% in June."):
        found, = [c for c in objections(line, source) if c.reason_code == "CAUSE_NOT_ESTABLISHED"]
        assert not found.firm


@pytest.mark.parametrize(("line", "source", "code"), [
    ("Rang 240 lapsed donors and won back 25% of them.", "Rang 240 lapsed donors. 96 picked up, and 24 of them gave again.", "WRONG_BASE_OR_VALUE"),    # 24 of the 96
    ("Packed 60 hampers between eight volunteers.", "There were eight volunteers on the hampers and we packed 60 each.", "PER_ITEM_VS_TOTAL"),
    ("Sold 60 prints in total.", "Sold 60 prints at each of three fairs.", "PER_ITEM_VS_TOTAL"),
])
def test_the_right_number_for_the_wrong_whole(line, source, code):
    assert [c.reason_code for c in objections(line, source) if c.firm] == [code]


def test_the_right_share_of_the_right_whole_is_left_alone():
    assert not [c for c in objections("Rang 240 lapsed donors and won back 10% of them.", "Rang 240 lapsed donors. 96 picked up, and 24 of them gave again.") if c.firm]


@pytest.mark.parametrize(("line", "said"), [
    ("Built a cache.", "I built a cache."), ("Co-wrote a paper.", "I co-wrote a paper."), ("Nominated for a prize.", "I was nominated for a prize."),
    ("Senior chemist.", "I was a senior chemist."), ("Reduced waste.", "I reduced waste."), ("Red team member.", "I was a red team member."),
    ("Fluent in Welsh.", "I am fluent in Welsh."), ("Three years as a baker.", "I spent three years as a baker."), ("I ran the stall.", "I ran the stall."),
    ("Welsh, French and Dutch.", "About me: Welsh, French and Dutch."),
])
def test_lines_get_their_subject_back(line, said):
    assert with_subject(line) == said


@pytest.mark.parametrize(("source", "unnamed"), [
    ("The timetable app is used by 30 drivers.", True),
    ("Median wait is 4 minutes.", True),
    ("Actual savings have not been measured.", True),
    ("Printed the timetable.", False),                       # a line without a subject is about the applicant
    ("Marta made the timetable app.", False),
    ("The timetable app came from Marta.", False),
    ("Our group maintains the timetable app.", False),
    ("The app is used daily. Marta and Jon planned it.", False),
])
def test_when_the_record_leaves_the_author_open(source, unnamed):
    assert author_unnamed("Built a timetable app.", read({"e1": source}, ["e1"])) is unnamed
    assert not author_unnamed("Chosen as team captain.", read({"e1": source}, ["e1"]))   # nobody's work, so nothing to assume


def test_a_subject_the_line_also_names_is_a_thing():
    record = read({"e1": "Ticketing took 3 hours a day. It now takes one."}, ["e1"])
    assert author_unnamed("Cut ticketing to one hour a day.", record) and not author_unnamed("Cut the paperwork to one hour a day.", record)
