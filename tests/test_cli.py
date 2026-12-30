import json

import pytest

from fakes import agrees, models, reader
from proofline import cli, runner
from proofline.cli import main


def test_check_reports_and_exits_by_verdict(capsys, monkeypatch):
    source = "Cut load time from 5 seconds to 3 seconds."
    assert main(["check", "Cut load time by 60%.", "--evidence", source]) == 1
    capsys.readouterr()
    assert main(["check", "Cut load time by 40%.", "--evidence", source]) == 3   # nothing is approved without a model
    assert "NO_OBJECTION" in {c["reason_code"] for c in json.loads(capsys.readouterr().out)["claims"]}
    monkeypatch.setattr(cli, "load_models", lambda args: models(grounding=reader(agrees)))
    assert main(["check", "Cut load time by 40%.", "--evidence", source, "--judge"]) == 0


def test_run_and_diff(tmp_path, capsys):
    assert main(["run", "--split", "starter", "--approach", "A,C-rules-only", "--out", str(tmp_path)]) == 0
    old, new = tmp_path / "starter-A-t1.json", tmp_path / "starter-C-rules-only-t1.json"
    capsys.readouterr()
    assert main(["diff", str(old), str(old), "--fail-on-regression"]) == 0
    assert main(["diff", str(old), str(new), "--fail-on-regression"]) == 0
    printed = capsys.readouterr().out
    assert "fixed: 14\n" in printed and "regressed: 0\n" in printed
    assert main(["diff", str(new), str(old), "--fail-on-regression"]) == 1


def test_unknown_approach_and_locked_test_are_refused(capsys):
    assert main(["run", "--approach", "D"]) == 2
    assert main(["run", "--split", "test", "--approach", "A"]) == 2
    assert "locked" in capsys.readouterr().err


def test_locked_test_refuses_uncommitted_code(monkeypatch):
    monkeypatch.setattr(runner, "git", lambda *a: " M src/proofline/engine.py" if a[0] == "status" else "abc")
    with pytest.raises(runner.LockedSplit):
        runner.open_test_split(["C"])


def test_runs_on_different_data_cannot_be_compared(tmp_path):
    for name, digest in (("a", "1"), ("b", "2")):
        (tmp_path / name).write_text(json.dumps({"dataset_sha256": digest, "split": "starter", "rows": {}}))
    assert main(["diff", str(tmp_path / "a"), str(tmp_path / "b")]) == 2
