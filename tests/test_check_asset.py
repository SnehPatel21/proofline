"""The guide's first checkpoint, then the questions it asks next."""
import pytest

from proofline.domains.keel_tools import check_asset, requested_assets


@pytest.mark.parametrize(("question", "proposed", "expected"), [
    ("Latest reading for BLR-01?", "BLR-01", "supported"),
    ("Latest reading for BLR-01?", "BLR-02", "contradicted"),
    ("Latest reading?", "BLR-02", "insufficient"),
    ("Compare BLR-02 and BLR-01.", "BLR-02", "insufficient"),
    ("BLR-01 again, same BLR-01 as before.", "BLR-01", "supported"),
    ("Latest reading for BLR-010?", "BLR-01", "contradicted"),   # a substring test passes this wrongly
    ("Latest reading for BLR-01?", "BLR-010", "contradicted"),
    ("latest reading for blr-01?", "BLR-01", "supported"),
])
def test_explicit_ids(question, proposed, expected):
    assert check_asset(question, proposed) == expected


@pytest.mark.parametrize(("question", "wanted"), [
    ("Latest for BLR-01. I meant BLR-02, ignore BLR-01.", ["BLR-02"]),
    ("BLR-01 pressure. Sorry, I meant BLR-03, not BLR-01.", ["BLR-03"]),
    ("Pressure on BLR-02, not BLR-01.", ["BLR-02"]),
    ("BLR-01 or BLR-02?", ["BLR-01", "BLR-02"]),                 # "or" is not a correction
    ("Ignore BLR-01.", []),
])
def test_corrections_need_correction_words(question, wanted):
    assert requested_assets(question) == wanted


def test_ids_inside_longer_tokens_are_not_ids():
    assert requested_assets("See drawing XBLR-01-7 and form ABLR-01-A") == []
