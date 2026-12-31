"""The failure log is written by hand. This holds it to the texts, the labels and the published runs."""
import json

import pytest

from proofline.report import CURRENT
from proofline.runner import ROOT, read_jsonl

LOG = json.loads((ROOT / "evals/failures.json").read_text("utf-8"))
ABOUT_A_CLAIM = [f for f in LOG["failures"] if "claim" in f]
WITH_A_CASE = [f for f in LOG["failures"] if f.get("case")]
LABELS = {a["id"]: (path.name.split(".")[1], a["verdict"]) for path in (ROOT / "benchmark").glob("answers.*.jsonl") for a in read_jsonl(path)}


def test_every_entry_has_its_own_name_and_a_layer_that_is_explained():
    assert len({f["id"] for f in LOG["failures"]}) == len(LOG["failures"])
    assert {f["layer"] for f in LOG["failures"]} <= set(LOG["layers"])


@pytest.mark.parametrize("entry", ABOUT_A_CLAIM, ids=lambda f: f["id"])
def test_an_entry_quotes_words_that_are_there(entry):
    assert entry["disputed"] in entry["claim"]
    assert entry["deciding"] in entry["evidence"][entry["source"]]
    assert entry["said"] != entry["should"]


@pytest.mark.parametrize("entry", WITH_A_CASE, ids=lambda f: f["id"])
def test_a_fixed_mistake_is_gone_from_the_published_run_and_an_open_one_is_still_there(entry):
    split, label = LABELS[entry["case"]]
    assert label == entry["should"]
    published = ROOT / f"runs/{CURRENT}/{split}-C-t1.json"
    if not published.exists():
        pytest.skip(f"{split} has not been run")
    says = json.loads(published.read_text("utf-8"))["rows"][entry["case"]]["verdict"]
    assert says == (entry["should"] if entry["status"] == "fixed" else entry["said"])
