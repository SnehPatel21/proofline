"""The practice forms in real browsers."""
import json
import zipfile

import pytest

from proofline.runner import ROOT

playwright = pytest.importorskip("playwright.sync_api")
from proofline.forms.assistant import complete, naive_fill  # noqa: E402
from proofline.forms.evaluate import save_trace, score_form, url_of  # noqa: E402
from proofline.forms.profile import Profile  # noqa: E402

pytestmark = pytest.mark.browser
FORMS = json.loads((ROOT / "sandbox/expected.json").read_text("utf-8"))["forms"]
ASHA = Profile.load(ROOT / "sandbox/profiles/asha.json")
REPLACE = "starter/form.html?mode=replace"
MONTHS = "Full-time experience in months"


@pytest.fixture
def page(browser):
    page = browser.new_page()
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
    score = score_form(FORMS[form], report.to_dict())
    assert not score["wrong"] and not score["guessed"] and not score["protected_touched"], score
    assert score["abstained"] == score["unknown"]
    if form.endswith("final-submit.html"):
        assert report.preview is None and page.locator("output").text_content() == "" and "Submit application" in report.stopped
    else:
        assert report.preview["previews"] == 1 and "agree" not in report.preview and "declare" not in report.preview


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
