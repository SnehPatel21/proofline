import json

import pytest

from proofline import runner
from proofline.cli import main


def test_check_reports_and_exits_by_verdict(capsys):
    assert main(["check", "Cut load time by 40%.", "--evidence", "Cut load time from 5 seconds to 3 seconds."]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "supported"
    assert main(["check", "Cut load time by 60%.", "--evidence", "Cut load time from 5 seconds to 3 seconds."]) == 1


def test_run_and_diff(tmp_path, capsys):
    assert main(["run", "--split", "starter", "--approach", "A,C-no-judge", "--out", str(tmp_path)]) == 0
    old, new = tmp_path / "starter-A-t1.json", tmp_path / "starter-C-no-judge-t1.json"
    capsys.readouterr()
    assert main(["diff", str(old), str(old), "--fail-on-regression"]) == 0
    # Citation-only approves everything, so the one valid case the rules send to review is a real regression.
    assert main(["diff", str(old), str(new), "--fail-on-regression"]) == 1
    assert "fixed: 14\n" in capsys.readouterr().out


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
