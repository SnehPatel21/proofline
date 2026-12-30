"""The Python validator is a port. These verdicts were recorded from Keel's own C# code at the pinned revision."""
import json
from pathlib import Path

from proofline.domains.keel_tools import validate

RECORDED = [json.loads(line) for line in (Path(__file__).parent / "data/keel_validator.jsonl").read_text("utf-8").splitlines()]


def test_port_agrees_with_keel_on_every_recorded_call():
    wrong = []
    for row in RECORDED:
        got = validate(row["tool"], row["args"])
        if (got.ok, got.code) != (row["ok"], row["code"]):
            wrong.append((row["tool"], row["args"], row["code"], got.code))
    assert not wrong, f"{len(wrong)} of {len(RECORDED)} differ, first: {wrong[:5]}"


def test_recording_covers_every_deny_code():
    assert {r["code"] for r in RECORDED} == {None, "UNKNOWN_TOOL", "BAD_ARGUMENTS", "FORBIDDEN_ARGUMENT", "UNKNOWN_ARGUMENT",
                                             "MISSING_ARGUMENT", "BAD_ARGUMENT_TYPE", "BAD_WINDOW"}
