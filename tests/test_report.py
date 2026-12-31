import json

import pytest

from proofline import report
from proofline.stats import score

ANSWERS = [{"id": f"c{i}", "family": f"resume/f{i // 2}", "phenomenon": "count", "verdict": v} for i, v in enumerate(["supported", "contradicted", "supported", "insufficient"])]


@pytest.fixture
def publish(tmp_path, monkeypatch):
    """Writes a run file with the verdicts given for the four cases above."""
    monkeypatch.setattr(report, "ROOT", tmp_path)

    def write(version, split, approach, *verdicts, trial=1, ms=1500, tokens=100):
        rows = {a["id"]: {"verdict": v, "error": None if v != "failed" else "timeout", "latency_ms": ms, "usage": {"prompt": tokens, "completion": 0}, "claims": []} for a, v in zip(ANSWERS, verdicts, strict=True)}
        for row in rows.values():
            row["verdict"] = "insufficient" if row["error"] else row["verdict"]
        path = tmp_path / f"runs/{version}/{split}-{approach}-t{trial}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"split": split, "approach": approach, "commit": "abcdef1234", "models": ["ollama/some-model"], "score": score(ANSWERS, rows), "rows": rows}), "utf-8")
    return write


def test_the_tables_hold_the_counts_of_the_run_files(publish):
    publish("v0.4", "probe4", "C", "supported", "contradicted", "insufficient", "contradicted")
    publish("v0.4", "probe4", "B", "supported", "supported", "supported", "failed")
    text = report.compose()
    [short, ours] = [line for line in text.splitlines() if line.startswith("| **Proofline v0.4** ")]
    assert short.strip("| ").split(" | ")[1:] == ["2/4", "0/2", "N/A", "N/A", "N/A", "N/A", "N/A"]
    assert ours.strip("| ").split(" | ")[1:] == ["2/4", "0/2 (0% to 66%)", "1/2 (9% to 91%)", "1/2", "3/4", "0/4", "1.5 s / 1.5 s", "10,000"]
    assert "refused 2 false claims here, and for 1 of them" in text
    [prompt] = [line for line in text.splitlines() if line.startswith("| One careful prompt (4B model) |") and "95%" not in line and " s / " in line]
    assert [prompt.split(" | ")[i] for i in (1, 6)] == ["2/4", "1/4"]       # the failed answer is wrong, though its placeholder says "insufficient"
    assert "commit `abcdef1`" in text and "`ollama/some-model`" in text


def test_a_lead_is_called_luck_until_the_cases_say_otherwise(publish, tmp_path):
    assert report.head_to_head([True] * 9 + [False], [False] * 9 + [True]) == {"only_first": 9, "only_second": 1, "chance": 22 / 1024}
    assert report.head_to_head([True, False], [True, False])["chance"] == 1          # both alike, so nothing to tell them apart
    publish("v0.4", "probe4", "C", "supported", "contradicted", "supported", "contradicted")
    publish("v0.4", "probe4", "B", "supported", "supported", "failed", "insufficient")
    assert report.case_by_case("probe4") == ""                                # without the labels there is nothing to compare
    (tmp_path / "benchmark").mkdir()
    (tmp_path / "benchmark/answers.probe4.jsonl").write_text("\n".join(json.dumps(a) for a in ANSWERS), "utf-8")
    text = report.case_by_case("probe4")
    assert "| One careful prompt (4B model) | all | 2 | 1 | 100% |" in text and "| One careful prompt (4B model) | true | 1 | 0 | 100% |" in text
    assert "Grounding model alone" not in text                                # it has not been run here
    assert report.leads().splitlines()[2:] == ["| One careful prompt (4B model) | 2 to 1, can be luck | N/A | N/A |"]


def test_a_set_whose_failures_were_known_is_no_fresh_one(publish):
    publish("v0.4", "probe4", "C", "supported", "contradicted", "insufficient", "contradicted")
    assert "whose failures were known" not in report.compose()
    publish("v0.4", "probe3", "C", "supported", "contradicted", "supported", "insufficient")
    assert "v0.4 gets 4/4 right on the third set of fresh pairs, whose failures were known when it was written, and 2/4 on the fourth" in report.compose()


def test_a_target_is_met_only_when_every_fresh_set_meets_it(publish):
    publish("v0.4", "probe4", "C", "supported", "contradicted", "supported", "insufficient")
    assert "| True claims kept: 90% | 2/2 (fresh pairs, fourth set) | yes |" in report.targets()
    publish("v0.4", "vitaminc3", "C", "insufficient", "contradicted", "supported", "insufficient")
    row = next(line for line in report.targets().splitlines() if line.startswith("| True claims kept"))
    assert row.endswith("| partly |") and "1/2 (claims by other people, third sample)" in row


def test_what_nobody_measured_says_so(publish):
    text = report.compose()
    assert text.count("N/A") >= 6 and "0 checked by a second person | **no**" in text
    assert text.count("Not run.") == 5 and "Nobody has sent one yet" in text and "Nobody has filled in a sheet yet" in text
    assert "100%" not in text


def test_an_older_baseline_stands_in_only_where_nothing_changed(publish):
    publish("v0.1", "probe", "B", "supported", "contradicted", "supported", "insufficient")
    publish("v0.1", "probe", "C", "supported", "contradicted", "supported", "insufficient")
    assert report.run("v0.4", "probe", "B") and report.run("v0.2", "probe", "B") and not report.run("v0.4", "probe", "C")


def test_what_the_last_version_scored_shows_before_the_new_one_has_run(publish):
    for trial in (1, 2):
        publish("v0.1", "probe", "C", "supported", "supported", "supported", "insufficient", trial=trial)
        publish("v0.1", "probe", "B", "supported", "contradicted", "supported", "insufficient", trial=trial)
    text = report.compose()
    assert "N/A. v0.4 has not been run on a set it has never seen." in text and "*Not approved*" not in text
    assert "| Fresh pairs, first set | Proofline v0.1 | 3, 3 | 1, 1 | 0 |" in text and "| Fresh pairs, first set | One careful prompt (4B model) | 4, 4 | 0, 0 | 0 |" in text
    assert "| 3/4, 1 | not run | not run | not run |" in text


def test_each_version_is_shown_on_the_pairs_that_were_new_to_it(publish):
    publish("v0.1", "test", "C", "supported", "contradicted", "supported", "insufficient")
    publish("v0.1", "probe", "C", "supported", "supported", "supported", "supported")
    publish("v0.2", "probe", "C", "supported", "contradicted", "supported", "insufficient")       # by then it knew these, so this belongs in another table
    publish("v0.2", "probe2", "C", "supported", "contradicted", "supported", "supported")
    publish("v0.2", "probe2", "B", "supported", "supported", "insufficient", "insufficient")
    lines = report.story().splitlines()[2:]
    assert [line.strip("| ").split(" | ")[:3] + [line.strip("| ").split(" | ")[-1]] for line in lines] == [
        ["v0.1", "Locked test", "4/4", "N/A"], ["v0.1", "Fresh pairs, first set", "2/4", "N/A"], ["v0.2", "Fresh pairs, second set", "3/4", "2/4"]]


def test_the_new_version_meets_the_old_one_case_by_case(publish, tmp_path):
    publish("v0.4", "probe4", "C", "supported", "contradicted", "supported", "contradicted")
    publish("v0.3", "probe4", "C", "insufficient", "supported", "supported", "insufficient")
    (tmp_path / "benchmark").mkdir()
    (tmp_path / "benchmark/answers.probe4.jsonl").write_text("\n".join(json.dumps(a) for a in ANSWERS), "utf-8")
    assert "| Proofline v0.3 | all | 2 | 1 | 100% |" in report.case_by_case("probe4")


def test_repeats_show_every_count_and_how_many_cases_moved(publish):
    for trial, last in enumerate(("insufficient", "supported", "insufficient"), 1):
        publish("v0.4", "probe4", "C", "supported", "contradicted", "supported", last, trial=trial)
    assert "| 4, 3, 4 | 0, 1, 0 | 1 |" in report.stability()


def test_only_the_marked_part_of_the_readme_is_replaced(publish):
    readme = f"# Title\n{report.START}\nold\n{report.END}\nThe rest \\1 stays.\n"
    once = report.with_results(readme)
    assert "old" not in once and once.startswith("# Title\n") and once.endswith("The rest \\1 stays.\n") and report.with_results(once) == once
    with pytest.raises(ValueError, match="needs the lines"):
        report.with_results("# Title\n")


@pytest.fixture
def all_fresh(publish, tmp_path):
    """Three fresh sets with the same four answers. The IDs differ, as they do in the real ones."""
    (tmp_path / "benchmark").mkdir(exist_ok=True)

    def write(version, approach, *verdicts, ms, tokens=100):
        for split in report.FRESH:
            publish(version, split, approach, *verdicts, ms=ms, tokens=tokens)
            path = tmp_path / f"runs/{version}/{split}-{approach}-t1.json"
            run = json.loads(path.read_text("utf-8"))
            run["rows"] = {f"{split}-{i}": row for i, row in run["rows"].items()}
            path.write_text(json.dumps(run), "utf-8")
            (tmp_path / f"benchmark/answers.{split}.jsonl").write_text("\n".join(json.dumps(a | {"id": f"{split}-{a['id']}"}) for a in ANSWERS), "utf-8")
    return write


def test_quality_and_cost_stand_side_by_side(all_fresh):
    all_fresh("v0.4", "C", "supported", "contradicted", "supported", "insufficient", ms=5000, tokens=200)
    assert report.worth_it() == ""                                             # nothing to compare with yet
    all_fresh("v0.3", "C", "supported", "supported", "supported", "insufficient", ms=10000)
    lines = report.costs().splitlines()[2:]
    assert lines == ["| **Proofline v0.4** | 12/12 | 0/6 | 6/6 | 5.0 s | 5.0 s | 20,000 | 0 |", "| Proofline v0.3 | 9/12 | 3/6 | 6/6 | 10.0 s | 10.0 s | 10,000 | 0 |"]
    said = report.worth_it()
    assert "starts at 5.0 s instead of 10.0 s, which is 50% less" in said and "0 of 4 (fresh pairs, fourth set)" in said
    [asked] = [line for line in report.review_asked().splitlines() if "95th percentile" in line]
    assert "−50% on the fresh pairs, −50% on all fresh sets together" in asked and asked.endswith("| yes |")


def test_faster_and_worse_does_not_count_as_met(all_fresh):
    all_fresh("v0.4", "C", "supported", "supported", "supported", "insufficient", ms=1000)
    all_fresh("v0.3", "C", "supported", "contradicted", "supported", "insufficient", ms=10000)
    [asked] = [line for line in report.review_asked().splitlines() if "95th percentile" in line]
    assert asked.endswith("| **no** |")
    all_fresh("v0.4", "C", "supported", "contradicted", "supported", "insufficient", ms=12000)
    [asked] = [line for line in report.review_asked().splitlines() if "95th percentile" in line]
    assert "+20% on the fresh pairs" in asked and asked.endswith("| **no** |")


def test_the_real_result_files_fill_every_section():
    """Each section reads files that other code writes, so a renamed key has to fail here and not leave a gap in the report."""
    text = report.compose()
    for name, section in {"forms": report.forms, "outside-1": report.strangers, "keel": report.keel, "boundaries": report.limits, "planted": report.scorers, "rewrite": report.rewriting}.items():
        there = report.load(f"runs/{name}.json")
        assert there is None or section() in text and section() and "Not run" not in section() or name == "rewrite" and "conditions" not in there
