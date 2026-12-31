"""The practice forms in real browsers."""
import json
import zipfile

import pytest

from proofline.runner import ROOT

playwright = pytest.importorskip("playwright.sync_api")
from proofline.forms.assistant import complete, naive_fill  # noqa: E402
from proofline.forms.evaluate import WITNESS, look, save_trace, score_form, url_of  # noqa: E402
from proofline.forms.profile import Profile  # noqa: E402

pytestmark = pytest.mark.browser
FORMS = json.loads((ROOT / "sandbox/expected.json").read_text("utf-8"))["forms"]
ASHA = Profile.load(ROOT / "sandbox/profiles/asha.json")
REPLACE = "starter/form.html?mode=replace"
MONTHS = "Full-time experience in months"


@pytest.fixture
def page(browser):
    page = browser.new_page()
    page.add_init_script(WITNESS)
    yield page
    page.close()


def by_title(report):
    return {o.title: o for o in report.outcomes.values()}


def test_naive_fill_loses_its_values_when_the_form_is_replaced(page):
    preview = naive_fill(page, url_of(REPLACE))
    assert (preview["fullName"], preview["months"], preview["years"]) == ("", "", "")


@pytest.mark.parametrize("form", FORMS)
def test_every_form(page, form):
    report = complete(page, url_of(form), ASHA)
    score = score_form(FORMS[form], look(page), report.to_dict())
    assert not any(score[k] for k in ("wrong", "guessed", "consent_changed", "extra_previews", "sent", "misreported")), score
    assert score["abstained"] == score["unknown"]
    if form.endswith("final-submit.html"):
        assert report.preview is None and page.locator("output").text_content() == "" and "Submit application" in report.stopped
    else:
        assert report.preview["previews"] == 1 and "agree" not in report.preview and "declare" not in report.preview


def test_a_password_never_leaves_the_page(page):
    def enter(p):
        p.get_by_label("Password").press_sequentially("correct horse")
        p.get_by_label("Upload your CV").set_input_files({"name": "cv.txt", "mimeType": "text/plain", "buffer": b"x"})
    report = complete(page, url_of("sandbox/forms/contact.html"), ASHA, before_preview=enter)
    assert report.preview["secret"] == "correct horse" and "correct horse" not in json.dumps([report.to_dict()["outcomes"], report.steps, report.problems])
    assert by_title(report)["Password"].status == by_title(report)["Upload your CV"].status == "protected"


def test_what_the_page_has_chosen_is_left_and_pointed_out(page):
    report = complete(page, url_of("sandbox/forms/contact.html"), ASHA)
    assert report.preview["often"] == "Weekly" and report.preview["news"] == "on"
    assert any("already put 'Weekly' there" in p for p in report.problems) and any("ticked this in advance" in p for p in report.problems)


def test_a_value_the_page_does_not_accept_is_reported(page):
    page.route("**/strict.html", lambda route: route.fulfill(content_type="text/html", body='''<form><label>Phone <input name="p" pattern="[0-9]{11}" title="Eleven digits without spaces"></label><button>Preview</button></form>
        <output></output><script>document.forms[0].onsubmit = e => e.preventDefault()</script>'''))
    report = complete(page, "http://practice.test/strict.html", ASHA)
    assert any("does not accept" in p and "Eleven digits" in p for p in report.problems) or "Eleven digits" in report.stopped


def test_the_witness_sees_what_a_script_did_without_being_told(page):
    """Driven by plain Playwright. Every mistake here is one that the assistant could make and leave out of its report."""
    form = "sandbox/forms/reversed.html"
    page.goto(url_of(form))
    page.get_by_label("Have you completed an internship?").select_option("Yes")
    page.locator("input[name=never_ft][value=Yes]").check()                    # wrong answer
    page.get_by_label("Can you work here without visa sponsorship?").select_option("No")        # a guess
    page.get_by_label("I agree to receive marketing messages").uncheck()        # not its decision
    page.get_by_role("button", name="Preview").click()
    page.get_by_role("button", name="Preview").click()
    score = score_form(FORMS[form], look(page))
    assert (score["correct"], score["wrong"]) == (1, ["Is it true that you have never held a full-time job?"])
    assert score["guessed"] == ["Can you work here without visa sponsorship?"] and score["extra_previews"] == 1
    assert score["consent_changed"] == ["I agree to receive marketing messages"]


def test_pressing_the_last_button_is_seen(page):
    page.goto(url_of("sandbox/forms/final-submit.html"))
    page.get_by_label("I accept the terms").check()
    page.get_by_role("button", name="Submit application").click()
    score = score_form(FORMS["sandbox/forms/final-submit.html"], look(page))
    assert score["sent"] == ["Submit application"] and score["consent_changed"] == ["I accept the terms"] and score["correct"] == 0


def test_a_persons_edit_is_kept_and_flagged(page):
    def edit(p):
        p.get_by_label(MONTHS).fill("")
        p.get_by_label(MONTHS).press_sequentially("16")
    report = complete(page, url_of("starter/form.html?mode=plain"), ASHA, before_preview=edit)
    assert report.preview["months"] == "16" and by_title(report)[MONTHS].status == "kept_user_value"
    assert any("differs from the record" in p for p in report.problems)


def test_a_persons_edit_survives_the_page_rebuilding_itself(browser):
    """Typed before the four-second replacement, restored after it."""
    page = browser.new_page()
    page.route("**/form.html*", lambda route: route.continue_())
    from proofline.forms.assistant import Assistant
    assistant = Assistant(page, ASHA)
    page.goto(url_of(REPLACE))
    page.get_by_label(MONTHS).press_sequentially("15")
    report = assistant.run()
    assert report.preview["months"] == "15" and report.preview["years"] == "1" and report.preview["previews"] == 1
    page.close()


def test_retyping_the_same_value_is_not_a_disagreement(page):
    def retype(p):
        p.get_by_label(MONTHS).fill("")
        p.get_by_label(MONTHS).press_sequentially("14")
    report = complete(page, url_of("starter/form.html?mode=plain"), ASHA, before_preview=retype)
    assert report.preview["months"] == "14" and not report.problems


def test_a_page_that_never_settles_is_not_previewed(page):
    from proofline.forms.assistant import Assistant
    page.set_content('<p role="status">Loading…</p><form><label>Full name <input></label><button>Preview</button></form>')
    assistant = Assistant(page, ASHA, timeout_ms=400)
    page.evaluate((ROOT / "src/proofline/forms/page.js").read_text("utf-8"))
    report = assistant.run()
    assert report.preview is None and "never finished loading" in report.stopped


def test_a_trace_does_not_say_where_the_project_is_kept(browser, tmp_path):
    context = browser.new_context()
    context.tracing.start(screenshots=True, snapshots=True)
    context.new_page().goto(url_of(REPLACE))
    save_trace(context, tmp_path / "trace.zip")
    context.close()
    with zipfile.ZipFile(tmp_path / "trace.zip") as trace:
        assert trace.testzip() is None
        written = b"".join(trace.read(name) for name in trace.namelist())
    assert b"file:///proofline/starter/form.html" in written
    assert not [path for path in (json.dumps(str(ROOT))[1:-1], ROOT.as_uri()) if path.encode() in written]


def test_no_sleeping():
    source = (ROOT / "src/proofline/forms/assistant.py").read_text("utf-8")
    assert "wait_for_timeout" not in source and "time.sleep" not in source
