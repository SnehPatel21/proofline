"""One line per distortion the first fresh set taught us, in wording that set does not use.

The first version of the checks missed most of these. `refuted` means no model may overrule it; `doubted` means the
reader decides; `silent` means the check must keep quiet, because the line is true.
"""
import pytest

from proofline.domains.resume import author_unnamed, check, with_subject
from proofline.evidence import is_job_ad, read
from proofline.model import CONTRADICTED, INSUFFICIENT, SUPPORTED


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


BEES = "Kept bees with my grandfather from May 2019 to July 2022."          # 38 or 39 months
TRAM = "Tram driver from February 2021 to April 2022, mostly line 9."      # 14 or 15
SHELTER = "Volunteer at the animal shelter, 14 months, every second Sunday."


@pytest.mark.parametrize(("line", "source", "true"), [
    ("Kept bees for three years.", BEES, True), ("Kept bees for four years.", BEES, False), ("Kept bees for 36 months.", BEES, False), ("Kept bees for exactly three years.", BEES, False),
    ("Drove a tram for one year.", TRAM, True), ("Drove a tram for a year and a half.", TRAM, False), ("Drove a tram for two years.", TRAM, False),
    ("Volunteered at an animal shelter for one year.", SHELTER, True), ("Volunteered at an animal shelter for two years.", SHELTER, False),
    ("Two and a half years of night shifts.", "Night shifts from June 2020 to January 2023.", True), ("Two and a half years of night shifts.", "Night shifts from June 2020 to August 2022.", False),
])
def test_whole_years_count_when_they_are_full(line, source, true):
    """The first version of the check refuted "three years" for three years and two months, and no labelled case had ever asked it."""
    assert bool(objections(line, source)) is not true


@pytest.mark.parametrize(("line", "source", "words"), [
    ("Warehouse clerk with three years of experience in cold storage.", "Warehouse clerk for 15 months.", "three years"),
    ("Planned 30 separate routes.", "Six routes were driven 30 times.", "30 separate routes"),
    ("Cut waste by 60%.", "Cut waste from 5 kg to 3 kg.", "60%"),
    ("Cut waste by 40%.", "Waste rose from 3 kg to 5 kg.", "Cut waste by 40%"),       # here the verb is wrong and not the number
])
def test_a_finding_marks_only_the_words_it_is_about(line, source, words):
    assert words in [c.text for c in objections(line, source)]


def test_a_missing_cause_is_a_doubt_even_when_a_rival_cause_is_on_record():
    line = "Raised ticket sales 20% by repainting the lobby."
    for source in ("Repainted the lobby in May. Ticket sales rose 20% in June, when a film festival also ran.", "Repainted the lobby in May. Ticket sales rose 20% in June."):
        found, = [c for c in objections(line, source) if c.reason_code == "CAUSE_NOT_ESTABLISHED"]
        assert not found.firm


@pytest.mark.parametrize(("source", "asked"), [
    ("Repainted the lobby in May, so ticket sales rose 20%.", False), ("Lobby repainted by me, two weeks of work, so three coats. Ticket sales rose 20%.", True),
    ("Repainted the lobby, so ticket sales rose 20%. The manager says it was also the new bar.", True), ("Repainted the lobby and ticket sales rose 20%, though nobody knows why.", True),
    ("Repainted the lobby, so ticket sales rose 20%. A cinema closed in the same month.", True), ("Ticket sales rose 20% after I repainted the lobby.", False),
])
def test_a_cause_needs_more_than_the_word_so(source, asked):
    assert ("CAUSE_NOT_ESTABLISHED" in [c.reason_code for c in objections("Raised ticket sales 20% by repainting the lobby.", source)]) is asked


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
    ("Water filter for a garden.", "About me: Water filter for a garden."), ("Newsletter with 90 readers.", "About me: Newsletter with 90 readers."),       # nobody was a water filter
    ("Event management for a choir.", "About me: Event management for a choir."), ("Event manager for a choir.", "I was an event manager for a choir."),
    ("Translation of two plays.", "I was responsible for the translation of two plays."), ("Design and testing of a kite.", "I was responsible for the design and testing of a kite."),
    ("Department of Physics tutor.", "About me: Department of Physics tutor."),
    ("As a volunteer, taught 14 pupils.", "As a volunteer, I taught 14 pupils."), ("In two years, grew the club from 20 to 45 members.", "In two years, I grew the club from 20 to 45 members."),
    ("At 17, youngest member of the crew.", "At 17, I was the youngest member of the crew."), ("Paid intern at a bakery.", "I was a paid intern at a bakery."),       # nobody paid an intern
    ("Paid suppliers on time.", "I paid suppliers on time."), ("Self-employed gardener.", "I was a self-employed gardener."), ("University tutor.", "I was a university tutor."),
    ("Hourly paid cleaner.", "I was an hourly paid cleaner."), ("Only cook on the night shift.", "I was the only cook on the night shift."), ("Smith at a forge.", "I was a smith at a forge."),
])
def test_lines_get_their_subject_back(line, said):
    assert with_subject(line) == said


@pytest.mark.parametrize(("line", "record", "person"), [
    ("Route planner for a bus company.", "I wrote a route planner for a bus company.", False), ("Route planner for a bus company.", "Route planner, bus company, 2021 to 2023.", True),
    ("Guide to 40 walks.", "The guide lists 40 walks.", False), ("Tour guide in Turin.", "I was the tour guide in Turin.", True),
])
def test_the_record_tells_a_person_from_a_thing(line, record, person):
    assert with_subject(line, said=record).startswith("I was a") is person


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


@pytest.mark.parametrize(("line", "source", "covered"), [
    ("Built an AI study helper.", "Built a study helper on Anthropic.", "AI"),
    ("Wrote a service that calls an LLM API.", "Wrote a service that calls ChatGPT and has two endpoints.", "LLM"),
    ("Moved a photo archive to AWS.", "Moved a photo archive to S3.", "AWS"),
    ("Kept sensor data in a NoSQL store.", "Kept sensor data in Cassandra.", "NoSQL"),
    ("Kept sensor data in an SQL store.", "Kept sensor data in postgres.", "SQL"),
    ("Has generative AI experience.", "Side project: a quiz generator on OpenAI.", "generative AI"),
])
def test_a_product_establishes_its_kind(line, source, covered):
    found = check(line, read({"e1": source}, ["e1"]))
    assert covered in [c.text for c in found if c.reason_code == "PRODUCT_OF_THIS_KIND" and c.quotes[0].text == source]
    assert not [c for c in found if c.reason_code == "UNSUPPORTED_TERM"]


@pytest.mark.parametrize(("line", "source", "code"), [
    ("Built a study helper on OpenAI.", "Built a study helper on an LLM API.", "UNSUPPORTED_TERM"),        # the kind does not name the product
    ("Built a study helper on OpenAI.", "Built a study helper on Anthropic.", "UNSUPPORTED_TERM"),         # and one product is not another
    ("Kept sensor data in an SQL store.", "Kept sensor data in a NoSQL store.", "UNSUPPORTED_TERM"),
    ("AI developer.", "Web developer. Built a study helper on OpenAI.", "TITLE_NOT_RECORDED"),             # nor does using a tool give anyone a title
    ("Two years of LLM experience.", "Two years as a web developer. Built a study helper on OpenAI.", "SKILL_TENURE_NOT_ESTABLISHED"),
    ("Professional LLM work.", "Hobby: a study helper on OpenAI.", "SETTING_CHANGED"),
])
def test_a_kind_does_not_reach_further_than_the_product(line, source, code):
    assert code in {c.reason_code for c in objections(line, source)}


@pytest.mark.parametrize(("line", "docs", "code", "verdict"), [
    ("Received the Halvorsen prize for young bakers.", ["Nominated for the Halvorsen prize for young bakers. It went to a baker from Oslo."], "AWARD_NOT_ESTABLISHED", CONTRADICTED),
    ("Received the Halvorsen prize for young bakers.", ["Nominated for the Halvorsen prize for young bakers."], "AWARD_NOT_ESTABLISHED", INSUFFICIENT),
    ("New watering plan saves 200 litres a week.", ["The new watering plan should save 200 litres a week. It will first be used in April."], "TARGET_STATED_AS_RESULT", CONTRADICTED),
    ("20 months as a full-time gardener.", ["Full-time gardener at Moss & Co., 1 January 2022 to 31 March 2023.", "Volunteer in the same garden, August to December 2021."], "EMPLOYMENT_CLASS_CHANGED", CONTRADICTED),
    ("Made unloading a van 90 minutes faster.", ["Unloading the van used to take 90 minutes. With my ramp it takes an hour."], "WRONG_BASE_OR_VALUE", CONTRADICTED),
    ("Sold 200 calendars for the choir.", ["The goal was 200 calendars for the choir. We sold 140."], "TARGET_STATED_AS_RESULT", CONTRADICTED),
    ("Served 600 lunches a week.", ["Holiday camp, 600 lunches in total over three weeks. I served them."], "PER_ITEM_VS_TOTAL", CONTRADICTED),
    ("Personally picked 300 kg of olives.", ["Three of us picked 300 kg of olives."], "SHARED_WORK_CLAIMED_ALONE", CONTRADICTED),
    ("Treated two foals for colic.", ["Two foals had colic in spring. The vet treated both and I walked them."], "ROLE_BELONGS_TO_ANOTHER", CONTRADICTED),
    ("Sang the solo at the harvest concert.", ["Harvest concert. Ines sang the solo, and I turned the pages."], "ROLE_BELONGS_TO_ANOTHER", CONTRADICTED),
    ("Carried out three root fillings.", ["Three root fillings this week. The dentist did all of them, and I mixed the cement."], "ROLE_BELONGS_TO_ANOTHER", CONTRADICTED),
])
def test_more_ways_to_say_too_much(line, docs, code, verdict):
    assert (code, verdict) in {(c.reason_code, c.verdict) for c in objections(line, *docs)}


@pytest.mark.parametrize(("line", "docs"), [
    ("Received the Halvorsen prize for young bakers.", ["Got the Halvorsen prize for young bakers in 2023."]),
    ("Won a scholarship for a summer school in Turin.", ["I won a scholarship for a summer school in Turin. It went to four students."]),
    ("Meal plan saves the kitchen 3 hours a week.", ["The meal plan saves the kitchen 3 hours a week."]),       # this plan is a thing and not an intention
    ("Designed a watering plan to save 200 litres a week.", ["My watering plan should save 200 litres a week. It will first be used in April."]),       # and this names a purpose
    ("15 months as a full-time gardener.", ["Full-time gardener at Moss & Co., 1 January 2022 to 31 March 2023.", "Volunteer in the same garden, August to December 2021."]),
    ("Made unloading a van 30 minutes faster.", ["Unloading the van used to take 90 minutes. With my ramp it takes an hour."]),
    ("Raised £900 for the roof.", ["The target was £900 for the roof and we reached it in May."]),
    ("Served 600 lunches a week.", ["Holiday camp, 600 lunches a week. I served them."]),
    ("Ran the bar at the summer fair.", ["Summer fair. Tomas ran the bar with me."]),
    ("Planted 40 trees along the canal.", ["40 trees along the canal. The team did them all in a day, and I was one of the four."]),
    ("Ran the bar at the summer fair.", ["Summer fair. I ran the bar and Tomas ran the grill."]),
    ("Helped run the bar at the summer fair.", ["Summer fair. Tomas runs the bar, I carry the crates."]),
    ("Presented the results to the board.", ["The engineer checked the results. I presented them to the board."]),
])
def test_the_same_wording_when_it_is_true(line, docs):
    assert not objections(line, *docs)


OFFICE = "I proposed a camera count of the ships. The office liked it and has not decided."


@pytest.mark.parametrize(("line", "source", "verdict"), [
    ("Introduced a camera count of the ships.", OFFICE, CONTRADICTED),
    ("Set up a tool library for the allotment.", "Suggested a tool library at the allotment meeting. They will vote on it in May.", CONTRADICTED),
    ("Launched a Sunday menu.", "I pitched a Sunday menu to the owner. She is still thinking about it.", CONTRADICTED),
    ("Introduced shorter handovers on the ward.", "I suggested shorter handovers. The sister said no.", CONTRADICTED),
    ("Started a reading hour for the children.", "My idea was a reading hour for the children.", INSUFFICIENT),          # nothing says what became of it
])
def test_an_idea_is_not_yet_a_change(line, source, verdict):
    [found] = [c for c in objections(line, source) if c.reason_code == "ONLY_PROPOSED"]
    assert found.verdict == verdict and not found.firm


@pytest.mark.parametrize(("line", "source"), [
    ("Proposed a camera count of the ships.", OFFICE),
    ("Introduced a quiet hour at the pool.", "Proposed a quiet hour at the pool. It has run every Tuesday since May."),
    ("Introduced shorter handovers.", "I suggested shorter handovers and the ward adopted them."),
    ("Set up a tool library.", "I suggested a tool library. We opened it in June with 40 tools."),
    ("Introduced a colour code for the shelves.", "Colour code for the shelves was my idea, and the whole shop uses it now."),
    ("Started a book club.", "Started a book club in 2022. I suggested the first book."),
    ("Opened the shop at weekends.", "Opened the shop at weekends. The owner asked whether I wanted to run it."),
])
def test_an_idea_that_was_taken_up_is_a_change(line, source):
    assert "ONLY_PROPOSED" not in {c.reason_code for c in objections(line, source)}


@pytest.mark.parametrize(("line", "source", "asked"), [
    ("Maintained an open-source chess clock.", "Open-source chess clock: I fixed one bug, merged in May.", True),          # one fix does not make anybody the maintainer
    ("Maintained an open-source chess clock.", "I maintain an open-source chess clock.", False),
    ("Maintained an open-source chess clock.", "Open-source chess clock, mine. I fix bugs as they come in.", False),
    ("Maintained an open-source chess clock.", "Open-source chess clock. I fixed one bug and became a maintainer in May.", False),
    ("Maintained the kitchen garden of a school.", "Kitchen garden of a school: weeded and watered it. Open-source chess clock: one bug fixed, the maintainer said thanks.", False),    # another thing
])
def test_a_fix_is_not_upkeep(line, source, asked):
    assert ("OWNERSHIP_NOT_ESTABLISHED" in {c.reason_code for c in objections(line, source)}) is asked


def test_another_maintainer_in_the_notes_settles_it():
    """A model reads one bug fix as "some level of maintenance". The notes name the person who has the last word."""
    line, source = "Maintained an open-source chess clock and fixed a bug in it.", "Open-source chess clock. I fixed a bug. My new sound is still open, the maintainer wants changes."
    [found] = [c for c in objections(line, source) if c.reason_code == "ROLE_BELONGS_TO_ANOTHER"]
    assert found.firm and found.verdict == CONTRADICTED and "the maintainer wants changes" in found.quotes[0].text
    assert not objections("Fixed a bug in an open-source chess clock.", source)


@pytest.mark.parametrize(("text", "is_ad"), [
    ("You bring two years of experience in warehouse planning.", True), ("What you bring: a forklift licence.", True), ("Your profile: a degree in chemistry and good French.", True),
    ("You have at least three years of experience with SAP.", True), ("You should be able to lift 20 kg.", True), ("What we offer: 30 days of holiday.", True),
    ("You have completed the first-aid course on 3 May 2024.", False), ("You have been awarded the Alder scholarship.", False), ("You passed the exam with 92%.", False),
    ("Your work on the harvest saved us a week.", False), ("Your results: 84 of 100 points.", False), ("You must have been tired after 30 deliveries.", False),
])
def test_you_can_mean_a_future_employee_or_the_applicant(text, is_ad):
    assert is_job_ad(text) == is_ad
