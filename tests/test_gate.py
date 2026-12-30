import json
import shutil
from pathlib import Path

import pytest

from proofline import gate, runner

CODE = {"module": "approaches", "id": runner.code_id("approaches")}
FRESH = {"code": CODE, "uncommitted": [], "dataset_sha256": "now"}


def rows(**verdicts):
    return {"rows": {i: {"verdict": v} for i, v in verdicts.items()}}


def test_one_newly_approved_false_claim_is_found_among_improvements():
    answers = [{"id": "true", "verdict": "supported"}, {"id": "slipped", "verdict": "contradicted"}, {"id": "known", "verdict": "insufficient"}, {"id": "fixed", "verdict": "contradicted"}]
    old = [rows(true="insufficient", slipped="contradicted", known="supported", fixed="supported")]
    new = [rows(true="supported", slipped="contradicted", known="supported", fixed="contradicted"),
           rows(true="supported", slipped="supported", known="supported", fixed="contradicted")]      # it is enough to slip once in three repeats
    assert gate.newly_approved(answers, old, new) == ["slipped"]
    assert gate.newly_approved(answers, old, new[:1]) == []


def test_an_outage_is_no_approval():
    answers, failed = [{"id": "a", "verdict": "contradicted"}], {"rows": {"a": {"verdict": "supported", "error": "timeout"}}}
    assert gate.newly_approved(answers, [rows(a="contradicted")], [failed]) == []


@pytest.mark.parametrize("change, why", [
    ({}, None), ({"code": None}, "which code"), ({"code": CODE | {"id": "older"}}, "other code"), ({"uncommitted": ["src/proofline/facts.py"]}, "facts.py"),
    ({"uncommitted": None}, "git"), ({"dataset_sha256": "before"}, "other cases"),
])
def test_a_result_counts_only_for_the_code_and_the_cases_it_was_made_with(change, why):
    found = gate.out_of_date(FRESH | change, "now")
    assert (found is None) if why is None else why in found


def test_the_fingerprint_covers_what_a_verdict_depends_on_and_nothing_else(tmp_path, monkeypatch):
    package = tmp_path / "proofline"
    shutil.copytree(Path(runner.__file__).parent, package, ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(runner, "__file__", str(package / "runner.py"))
    before = runner.code_id("approaches")
    assert before == CODE["id"]
    for name, matters in {"api.py": False, "report.py": False, "domains/amounts.py": True, "dates.py": True, "data/keel_catalog.json": True}.items():
        path = package / name
        text = path.read_text("utf-8")
        path.write_text(text + "\n", "utf-8")
        assert (runner.code_id("approaches") != before) == matters, name
        path.write_text(text, "utf-8")


def test_a_missing_result_blocks(tmp_path, monkeypatch):
    monkeypatch.setattr(gate, "ROOT", tmp_path)
    monkeypatch.setattr(gate, "trials", lambda *_: [])
    (tmp_path / "runs").mkdir()
    for name in gate.OTHERS[1:]:
        (tmp_path / f"runs/{name}.json").write_text(json.dumps(FRESH), "utf-8")
    assert gate.blockers() == [f"runs/{gate.OTHERS[0]}.json is missing."]
