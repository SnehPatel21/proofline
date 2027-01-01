"""The mistakes on the website's front page. What is shown before the checks have started in the browser is a recording, and it must not be out of date."""
import importlib.util
import json
import re

import pytest

from proofline.runner import ROOT, code_id

spec = importlib.util.spec_from_file_location("front", ROOT / "tools/front.py")
front = importlib.util.module_from_spec(spec)
spec.loader.exec_module(front)
SAVED = json.loads(front.RESULTS.read_text("utf-8"))
TRIES = [(story["id"], one) for story in json.loads(front.STORIES.read_text("utf-8"))["stories"] for one in story.get("tries", [])]


def test_the_recorded_answers_belong_to_this_code():
    assert set(SAVED["rows"]) == set(front.cases()) and SAVED["code"] == code_id("approaches")


@pytest.mark.parametrize("name", list(front.cases()))
def test_the_checks_still_say_what_the_page_shows(name):
    assert SAVED["rows"][name]["checks"] == front.by_checks(front.cases()[name])


def test_each_story_opens_with_a_mistake_that_a_check_finds():
    for story in {s for s, _ in TRIES}:
        first = next(one for s, one in TRIES if s == story)
        assert not first["true"] and first["id"] == "start"
        said = SAVED["rows"][f"{story}/start/line"]["checks"]["claims"]
        assert any(c["verdict"] != "supported" and c["reason_code"] != "NO_OBJECTION" for c in said)


@pytest.mark.parametrize("name", list(front.cases()))
def test_the_complete_system_was_right_about_it(name):
    """The page says so without a word of doubt. If this fails one day, the page has to show the mistake."""
    story, one, part = name.split("/")
    sound = {t["id"]: t["true"] for s, t in TRIES if s == story}[one] or part == "call" and SAVED["rows"][name]["checks"]["verdict"] != "contradicted"
    assert (SAVED["rows"][name]["full"]["verdict"] == "supported") == sound


def test_the_link_to_the_complete_system_fills_in_the_issue_form():
    """GitHub ignores a field that the form does not have, so a typing mistake would show nobody an error."""
    form = (ROOT / ".github/ISSUE_TEMPLATE/break-it.yml").read_text("utf-8")
    code = (ROOT / "web/components/BreakIt.tsx").read_text("utf-8")
    sent = code[code.index('template: "break-it.yml"'):].split("};", 1)[0]
    assert all(f"{field}:" in sent and f"id: {field}\n" in form for field in ("claim", "evidence", "about"))
    kinds = re.search(r'label: "What is it about\?", options: \[(.+?)\]', form).group(1).split(", ")
    assert len(kinds) == 2 and all(f'"{kind}"' in sent for kind in kinds)
