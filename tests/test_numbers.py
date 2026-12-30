"""Generated before-and-after records. Whatever the numbers and the phrasing, a true line is never refuted and a false one never passes.

The hand-written cases only cover the wording somebody thought of. This file is what found that "Reduced waste to 7%" was
being refuted because its percentage was read as the size of a change.
"""
import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from proofline.domains.resume import check
from proofline.evidence import read
from proofline.model import CONTRADICTED, SUPPORTED

UNITS = {"%": "error rate", " ms": "page load time", " minutes": "average wait", " GB": "backup size", " tickets": "weekly backlog", " euros": "monthly bill"}
SOURCES = [
    "The {thing} went from {a} to {b}.", "The {thing} was {a} before the change and {b} after.", "The {thing} used to be {a}. It is now {b}.",
    "The {thing} is now {b} instead of {a}.", "Since the change the {thing} went from {a} to {b}, measured the same way.",
]
values = st.integers(2, 95)
sources, units = st.sampled_from(SOURCES), st.sampled_from(sorted(UNITS))


def judge(line, source):
    return [c for c in check(line, read({"e1": source}, ["e1"])) if c.verdict != SUPPORTED]


def facts(before, after, unit, template):
    a, b, thing = f"{before}{unit}", f"{after}{unit}", UNITS[unit]
    return a, b, thing, template.format(a=a, b=b, thing=thing), "Reduced" if after < before else "Raised"


@settings(max_examples=400, deadline=None)
@given(values, values, units, sources)
def test_true_lines_are_never_refuted(before, after, unit, template):
    assume(before != after)
    a, b, thing, source, verb = facts(before, after, unit, template)
    share = f"{abs(after - before) / before * 100:.4g}"
    lines = [f"{verb} the {thing} from {a} to {b}.", f"{verb} the {thing} to {b}.", f"{verb} the {thing} by {share}%.", f"Improved the {thing} from {a} to {b}."]
    if unit == "%":
        lines.append(f"{verb} the {thing} by {abs(after - before)} percentage points.")
    for line in lines:
        assert not [c for c in judge(line, source) if c.firm], (line, source)


def test_the_level_before_a_change_is_not_the_size_of_it():
    found = judge("Raised the error rate by 6%.", "The error rate went from 6% to 12%.")
    assert [c.reason_code for c in found if c.verdict == CONTRADICTED] == ["POINTS_VS_PERCENT"]


@settings(max_examples=400, deadline=None)
@given(values, values, units, sources)
def test_false_lines_always_meet_an_objection(before, after, unit, template):
    assume(before != after)
    a, b, thing, source, verb = facts(before, after, unit, template)
    share, wrong_base = abs(after - before) / before * 100, abs(after - before) / after * 100
    lines = [f"{verb} the {thing} from {b} to {a}.", f"{verb} the {thing} to {a}."]
    if abs(share - wrong_base) > 2:
        lines.append(f"{verb} the {thing} by {wrong_base:.4g}%.")
    if unit == "%" and abs(share - abs(after - before)) > 2:
        lines.append(f"{verb} the {thing} by {abs(after - before)}%.")       # percentage points told as percent
    for line in lines:
        assert [c for c in judge(line, source) if c.verdict == CONTRADICTED], (line, source)


@pytest.mark.parametrize(("line", "source"), [
    ("Trimmed waste to 12%.", "Waste was 12% before the change and 7% after."),
    ("Raised the pass rate to 60% of pupils.", "The pass rate went from 60% to 75% of pupils."),
    ("Shrank the installer to 60% of its old size.", "The installer went from 50 MB to 20 MB."),
])
def test_levels_and_shares_are_told_apart(line, source):
    assert [c for c in judge(line, source) if c.verdict == CONTRADICTED]


@pytest.mark.parametrize(("line", "source"), [
    ("Trimmed waste to 7%.", "Waste was 12% before the change and 7% after."),
    ("Raised the pass rate to 75% of pupils.", "The pass rate went from 60% to 75% of pupils."),
    ("Shrank the installer to 40% of its old size.", "The installer went from 50 MB to 20 MB."),
    ("Improved the error rate by 50%.", "The error rate went from 8% to 4%."),
])
def test_the_true_half_of_each_pair(line, source):
    assert not judge(line, source)
