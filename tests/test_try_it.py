"""The answer to an issue. What stands in it was written by a stranger."""
import importlib.util
import json

import pytest

from fakes import broken, models, reader, reply
from proofline.runner import ROOT

spec = importlib.util.spec_from_file_location("try_it", ROOT / "tools/try_it.py")
try_it = importlib.util.module_from_spec(spec)
spec.loader.exec_module(try_it)

BODY = "### Claim\r\n\r\nI led the audit.\r\n\r\n### Evidence\r\n\r\nI helped with the audit.\nAnna led it. Thanks @anna\r\n\r\n### Expected\r\n\r\ncontradicted\r\n\r\n### What is it about?\r\n\r\nA résumé"


def test_an_issue_becomes_a_case():
    case, expected = try_it.case_of({"issue": {"body": BODY}})
    assert case == {"domain": "resume", "proposal": "I led the audit.", "evidence": {"e1": "I helped with the audit.\nAnna led it. Thanks @anna"}, "citations": ["e1"]} and expected == "contradicted"
    assert try_it.case_of({"issue": {"body": BODY.replace("A résumé", "Something else")}})[0]["domain"] == "general"
    assert try_it.case_of({"inputs": {"claim": "x", "evidence": "y", "expected": "", "about": "résumé"}}) == ({"domain": "resume", "proposal": "x", "evidence": {"e1": "y"}, "citations": ["e1"]}, "")


@pytest.mark.parametrize("body", ["", None, "Hello", BODY.replace("I led the audit.", "_No response_"), BODY.replace("I led", "I " + "x" * 600), BODY.replace("Anna led", "x" * 7000)])
def test_what_cannot_be_checked_gets_an_explanation(body, tmp_path, monkeypatch):
    with pytest.raises(try_it.Incomplete):
        try_it.case_of({"issue": {"body": body}})
    (tmp_path / "event.json").write_text(json.dumps({"issue": {"body": body}}), "utf-8")
    monkeypatch.setattr("sys.argv", ["try_it.py", str(tmp_path / "event.json"), str(tmp_path / "answer.md")])
    assert try_it.main() == 0 and (tmp_path / "answer.md").read_text("utf-8").strip()


def test_the_answer_shows_its_reasons_and_notifies_nobody():
    case, expected = try_it.case_of({"issue": {"body": BODY}})
    ready = models(grounding=reader(lambda *_: reply(False, "Anna led it. Thanks @anna", "The text says that @anna led it. </details> <img src=x>")), conflict=lambda _: True)
    text = try_it.answer(case, expected, ready)
    assert text.startswith("**Contradicted.** You expected *contradicted*, so we agree.") and "| Stage | Outcome |" in text
    assert "@anna" not in text and "@\u200banna" in text
    assert all(line.startswith("    ") for line in text.splitlines() if "anna" in line or "<img" in line)      # an indented block is shown and not read as mark-up
    assert "one of us is wrong" in try_it.answer(case, "supported", ready)


def test_an_outage_is_no_verdict():
    case, _ = try_it.case_of({"issue": {"body": BODY.replace("I led the audit.", "I enjoyed the audit.")}})
    assert "there is no verdict" in try_it.answer(case, "", models(grounding=broken))


def test_no_text_of_an_issue_reaches_a_command_line():
    flow = (ROOT / ".github/workflows/try-it.yml").read_text("utf-8")
    assert "issue.body" not in flow and "issue.title" not in flow and "inputs." not in flow
