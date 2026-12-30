"""Understanding a field, and what goes into a trace, without a browser."""
import json
from pathlib import PurePosixPath, PureWindowsPath

import pytest

from proofline.forms.evaluate import without_folder
from proofline.forms.profile import Profile
from proofline.forms.questions import ASK, FILL, LEAVE, PROTECTED, Field, understand
from proofline.runner import ROOT

ASHA = Profile.load(ROOT / "sandbox/profiles/asha.json")


def ask(label, type="number", **kw):
    return understand(Field("k", label, type, **kw), ASHA)


@pytest.mark.parametrize(("label", "kw", "value"), [
    ("Full-time experience in months", {}, "14"),
    ("Months spent interning", {}, "4"),
    ("Total months of work, including internships", {}, "18"),
    ("Months of employment, not counting internships", {}, "14"),
    ("Completed years of full-time experience", {}, "1"),
    ("Years of full-time experience", {"step": "0.1"}, "1.2"),
    ("Years of full-time experience", {"step": "0.01"}, "1.17"),
    ("Years of full-time experience", {"step": "0.5"}, "1"),
])
def test_one_history_many_units(label, kw, value):
    answer = ask(label, **kw)
    assert (answer.action, answer.value) == (FILL, value)
    assert answer.quotes and all(q.is_genuine(ASHA.sources) for q in answer.quotes)


@pytest.mark.parametrize("label", [
    "How many years of professional Python development experience do you have?", "Years of Python", "Months of full-time Python",
    "Years of Kubernetes experience", "Years of full-time experience", "Expected salary", "Notice period in weeks", "Months of volunteering work",
    "Favourite colour", "How many months?",
])
def test_the_assistant_asks_instead_of_guessing(label):
    answer = ask(label)
    assert answer.action == ASK and answer.value == "" and answer.question


YES_NO = {"type": "select", "options": ("Yes", "No")}


@pytest.mark.parametrize(("label", "value"), [
    ("Have you worked full-time before?", "Yes"),
    ("Have you never worked full-time?", "No"),
    ("Is it true that you haven't completed an internship?", "No"),
    ("Have you used Python?", "Yes"),
])
def test_reversed_wording_flips_the_answer(label, value):
    assert ask(label, **YES_NO).value == value


@pytest.mark.parametrize("label", [
    "Will you need sponsorship?", "Can you work without sponsorship?", "Are you authorised to work in Ireland?",
    "Have you used Python professionally?", "Have you ever volunteered?", "Do you have a disability?",
])
def test_unknown_yes_no_questions_go_to_the_person(label):
    assert ask(label, **YES_NO).action == ASK


@pytest.mark.parametrize("label", ["I certify the answers above", "I agree to the terms", "Subscribe me", "I consent to a background check"])
def test_every_checkbox_is_protected(label):
    assert ask(label, type="checkbox").action == PROTECTED


def test_declarations_are_protected_even_as_a_text_box():
    assert ask("Type your full name to certify this application", type="text").action == PROTECTED


def test_optional_and_unknown_is_left_blank_without_a_question():
    answer = ask("Portfolio link (optional)", type="url")
    assert answer.action == LEAVE and not answer.question


def test_a_fact_without_a_genuine_quote_is_refused():
    data = json.loads((ROOT / "sandbox/profiles/asha.json").read_text("utf-8"))
    data["employment"][0]["quote"] = "worked full-time for ten years"
    with pytest.raises(ValueError, match="Not in letter"):
        Profile.from_dict(data)


@pytest.mark.parametrize(("root", "address", "path", "left"), [
    (PureWindowsPath("D:/my files/proofline"), "file:///D:/my%20files/proofline/starter/form.html", r"D:\\my files\\proofline\\tests", r".\\tests"),
    (PurePosixPath("/home/me/proofline"), "file:///home/me/proofline/starter/form.html", "/home/me/proofline/tests", "./tests"),
])
def test_the_folder_is_cut_from_addresses_and_from_paths(root, address, path, left):
    body = json.dumps({"url": "ADDRESS", "file": "PATH"}).replace("ADDRESS", address).replace("PATH", path)
    cut = without_folder(body.encode(), root).decode()
    assert json.loads(cut) == {"url": "file:///proofline/starter/form.html", "file": json.loads(f'"{left}"')}
