"""Which words belong to which field? One small page for every way of arranging them, in real browsers.

The names in the markup say nothing here, so the words and where they stand have to do it.
"""
import pytest

from proofline.runner import ROOT

pytest.importorskip("playwright.sync_api")
from proofline.forms.assistant import complete  # noqa: E402
from proofline.forms.profile import Profile  # noqa: E402

pytestmark = pytest.mark.browser
ASHA = Profile.load(ROOT / "sandbox/profiles/asha.json")
FIRST, LAST = "<input name=q1>", "<input name=q3>"
MIDDLE = "<input name=q2>"
KNOWN, NOTHING = {"q1": "Asha", "q3": "Demo"}, {"q1": "", "q3": ""}
WITH_MIDDLE = KNOWN | {"q2": ""}

LAYOUTS = {
    "words above, each in a block of its own": (f"<p>First name</p><p>{FIRST}</p><p>Middle name</p><p>{MIDDLE}</p><p>Last name</p><p>{LAST}</p>", WITH_MIDDLE),
    "words below, each pair in a box": (f"<label>Full name *</label><div><div>{FIRST}<div>First name</div></div><div>{MIDDLE}<div>Middle name</div></div><div>{LAST}<div>Last name</div></div></div>", WITH_MIDDLE),
    "words below, all in one row": (f"<div>{FIRST}<i>First name</i>{MIDDLE}<i>Middle name</i>{LAST}<i>Last name</i></div>", WITH_MIDDLE),
    "words before, all in one row": (f"First name {FIRST} Middle name {MIDDLE} Last name {LAST}", WITH_MIDDLE),
    "words after a line break": (f"First name<br>{FIRST}<br>Middle name<br>{MIDDLE}<br>Last name<br>{LAST}<br>", WITH_MIDDLE),
    "a table with the words on the left": (f"<table><tr><td>First name<td>{FIRST}<tr><td>Middle name<td>{MIDDLE}<tr><td>Last name<td>{LAST}</table>", WITH_MIDDLE),
    "a list of terms": (f"<dl><dt>First name<dd>{FIRST}<dt>Middle name<dd>{MIDDLE}<dt>Last name<dd>{LAST}</dl>", WITH_MIDDLE),
    "labels that point nowhere": (f"<div><label for=x>First name</label>{FIRST}<small>As in your passport.</small></div><div><label>Last name</label>{LAST}</div>", KNOWN),
    "a hint after the field": (f"<div><b>First name</b>{FIRST}<small>We never share it</small></div><div><b>Last name</b>{LAST}</div>", KNOWN),
    "an instruction over everything": (f"<p>Please fill in the form.</p><div>First name {FIRST}</div><div>Last name {LAST}</div>", KNOWN),
    "grey words inside the fields": ("<h1>Personal</h1><h1>Apply</h1><input name=q1 placeholder='First name'><input name=q2 placeholder='Middle name'><input name=q3 placeholder='Enter last name'>", WITH_MIDDLE),
    "only an example inside the field": ("<div>Email<input name=q1 placeholder='ex: me@example.com'></div><div><input type=tel name=q2 placeholder='0300-1234567'></div>", {"q1": "asha@example.org", "q2": "020 7946 0123"}),
    # Nobody can say which words belong to which field, so nothing is entered.
    "a heading row over a row of fields": (f"<table><tr><th>First name<th>Last name<tr><td>{FIRST}<td>{LAST}</table>", NOTHING),
    "once before and once after": (f"<div>{FIRST} First name<br>Last name {LAST}</div>", NOTHING),
    "words on both sides": (f"<div>First name {FIRST} Middle name {MIDDLE} Last name {LAST} please</div>", {"q1": "", "q2": "", "q3": ""}),
    "no words at all": (f"<div>{FIRST}{LAST}</div>", NOTHING),
    # Other people's details.
    "under a heading": (f"<h1>Apply</h1><h2>You</h2><label>First name {FIRST}</label><h2>Emergency contact</h2><label>First name <input name=q2></label><label>Phone <input name=q4></label>", {"q1": "Asha", "q2": "", "q4": ""}),
    "under words over a group": (f"<div>First name {FIRST}</div><div>Your last employer<div><div>Name <input name=q2></div><div>Phone <input name=q4></div></div></div>", {"q1": "Asha", "q2": "", "q4": ""}),
    "a father's name under a heading of his own": ("<h2>Student</h2><label>Name <input name=q1></label><h2>Father's details</h2><label>Name <input name=q2></label>", {"q1": "Asha Demo", "q2": ""}),
    # The label and the markup disagree.
    "a field sent as something else": ("<label>First name <input name=middleName></label><label>Last name <input name=q3></label>", {"middleName": "", "q3": "Demo"}),
    # One phone number, and what the page takes.
    "a number in parts": ("<div>Phone number<div><div><input name=q1><i>Area code</i></div><div><input name=q2><i>Phone number</i></div></div></div>", {"q1": "", "q2": ""}),
    "a list of country codes beside it": ("<div>Phone <select name=q1><option value=''>Code<option>+1<option>+44</select><input name=q2 type=tel></div>", {"q1": "", "q2": ""}),
    "digits only": ("<label>Phone <input name=q1 pattern='[0-9]{11}'></label>", {"q1": "02079460123"}),
    "a hyphen after the fourth digit": ("<label>Phone <input name=q1 pattern='[0-9]{4}-[0-9]{7}'></label>", {"q1": "0207-9460123"}),
    "a field for numbers": ("<label>Phone <input name=q1 type=number></label>", {"q1": "02079460123"}),
    "at most eleven characters": ("<label>Phone <input name=q1 maxlength=11></label>", {"q1": "02079460123"}),
    "ten digits, which it does not have": ("<label>Phone <input name=q1 pattern='[0-9]{10}' title='ten digits'></label>", {"q1": ""}),
    "a zip code of five digits": ("<label>Postcode <input name=q1 pattern='[0-9]{5}'></label>", {"q1": ""}),
}


@pytest.fixture
def filled(browser, tmp_path):
    def run(body):
        target = tmp_path / "page.html"
        target.write_text(f"<!doctype html><meta charset=utf-8><title>x</title><form>{body}<button>Submit</button></form>", "utf-8")
        page = browser.new_page()
        page.set_default_timeout(1000)
        report = complete(page, target.as_uri(), ASHA)
        values = page.evaluate("Object.fromEntries([...document.querySelectorAll('input,select,textarea')].map(e => [e.name, e.value]))")
        page.close()
        return values, report
    return run


@pytest.mark.parametrize("name", LAYOUTS)
def test_the_right_words_or_none(filled, name):
    body, want = LAYOUTS[name]
    values, report = filled(body)
    assert values == want
    assert sum(o.status == "filled" for o in report.outcomes.values()) == sum(bool(v) for v in want.values())
    assert all(o.question for o in report.outcomes.values() if o.status == "needs_person")


NAMES = {
    "a table to tick": ("<table><tr><th>Skill<th>Some<th>Much<tr><td>Excel<td><input type=radio name=a value=1><td><input type=radio name=a value=2><tr><td>Word<td><input type=radio name=b value=1><td><input type=radio name=b value=2></table>", ["Excel", "Word"]),
    "choices with their words before them": ("<label>City <input name=c></label><h4>Will you move?</h4><label>Yes</label><input type=radio name=a><label>No</label><input type=radio name=a><label>Town <input name=d></label>", ["City", "Will you move?", "Town"]),
    "choices with their words after them": ("Name: <input name=n><br>Do you run? <input type=radio name=a> Yes <input type=radio name=a> No<p>What do you read?</p><input type=checkbox name=b> Books <input type=checkbox name=c> Papers<br>Which films? <select name=d><option>One</select>",
                                            ["Name:", "Do you run?", "Books", "Papers", "Which films?"]),
    "a heading over one field that says more": ("<h2>One</h2><section><h2>More questions</h2><textarea name=a placeholder='Why us?'></textarea></section>", ["Why us?"]),
    "a heading that is the question": ("<section><h3>Your city</h3><input name=a></section><section><h3>Your country</h3><input name=b></section>", ["Your city", "Your country"]),
    "words below, and a pair in a row of its own": ("<div><div><input name=a><i>Line 2</i></div><div><div><input name=b><i>City</i></div><div><input name=c><i>State</i></div></div></div>", ["Line 2", "City", "State"]),
    "one after another without words": ("<div>Weight <input name=a></div><input name=b><input name=c>", ["Weight", "the field after “Weight”", "the 2nd field after “Weight”"]),
    "nothing to go by": ("<input name=a><input name=b><input name=c>", ["the first field of the page", "the 2nd field of the page", "the 3rd field of the page"]),
}


@pytest.mark.parametrize("name", NAMES)
def test_every_field_is_called_what_a_person_would_call_it(filled, name):
    body, want = NAMES[name]
    _, report = filled(body)
    assert [o.title for o in report.outcomes.values()] == want


def test_the_person_is_told_which_field_is_meant(filled):
    _, report = filled(LAYOUTS["words below, each pair in a box"][0] + "<div>Date of birth<div><div><select name=q8><option>Please select a month<option>May</select><i>Month</i></div><div><select name=q9><option>Please select a day<option>1</select><i>Day</i></div></div></div>")
    titles = [o.title for o in report.outcomes.values()]
    assert titles == ["Full name * / First name", "Full name * / Middle name", "Full name * / Last name", "Date of birth / Month", "Date of birth / Day"]
    assert report.problems == []          # "Please select a month" is not something the page has filled in


def test_a_complaint_beside_a_field_does_not_become_its_name(filled):
    """The page objects while somebody types, and takes it back. The field stays the same field."""
    complain = "<script>for (const e of document.querySelectorAll('input')) e.oninput = () => { const s = document.createElement('span'); s.className = 'error-message'; s.textContent = 'Too short'; e.before(s); };</script>"
    values, report = filled(f"<div>First name {FIRST}</div><div>Last name {LAST}</div>" + complain)
    assert values == KNOWN and [o.title for o in report.outcomes.values()] == ["First name", "Last name"]


def test_why_a_number_was_not_entered(filled):
    _, report = filled(LAYOUTS["ten digits, which it does not have"][0])
    outcome = next(iter(report.outcomes.values()))
    assert outcome.status == "needs_person" and "020 7946 0123" in outcome.why and "ten digits" in outcome.why and outcome.quotes


def test_what_nobody_can_see_or_change_is_left_alone(filled):
    """A field in a closed section has its place on the page, and still nobody can type into it. A read-only one cannot be changed either."""
    values, report = filled(f"<label>First name {FIRST}</label><details><summary>More about you</summary><label>Last name {LAST}</label></details><label>Email <input name=q5 readonly></label>"
                            "<details open><summary>Reach you</summary><label>Phone <input name=q4></label></details><details><summary>Help</summary><p>Write to us.</p></details>")
    assert values == {"q1": "Asha", "q3": "", "q4": "020 7946 0123", "q5": ""}
    assert [o.title for o in report.outcomes.values()] == ["First name", "Phone"]
    assert report.problems == ["“More about you” is folded shut, and what it asks was not read. Please open it."]


@pytest.mark.parametrize(("change", "holds", "status", "said"), [
    ("e.target.value = e.target.value.toUpperCase()", "DEMO", "filled", ["Last name: the page holds 'DEMO' where the record says 'Demo'. Please check it."]),
    ("e.target.value = ''", "", "needs_person", []),
])
def test_what_the_page_does_not_keep_is_not_called_filled(filled, change, holds, status, said):
    values, report = filled(f"<label>First name {FIRST}</label><label>Last name {LAST}</label><script>document.querySelector('[name=q3]').oninput = e => {{ {change}; }}</script>")
    last = list(report.outcomes.values())[-1]
    assert "still changing" in report.stopped and values["q3"] == holds
    assert (last.status, last.value, bool(last.question)) == (status, holds, status == "needs_person") and "did not keep" in last.why
    assert report.problems == said


def test_a_question_that_the_page_took_back_is_not_called_filled(filled):
    """The next answer makes the page drop the question before it."""
    _, report = filled(f"<div id=a><label>First name {FIRST}</label></div><label>Last name {LAST}</label><script>document.querySelector('[name=q3]').oninput = () => document.querySelector('#a').remove()</script>")
    first, last = report.outcomes.values()
    assert (first.status, first.value, last.status, last.value) == ("left_blank", "", "filled", "Demo") and "taken" in first.why and not first.question
