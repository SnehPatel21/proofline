"""Somebody else's hidden set: sealed before anybody here sees it, run once, and published however it went."""
import json

import pytest

from fakes import agrees, models, reader
from proofline import sealed
from proofline.runner import code_id
from proofline.sealed import Refused, fingerprint, gaps, read, unseal

LINES = [{"claim": "I led the audit.", "evidence": {"e1": "I helped with the audit."}, "verdict": "contradicted", "why": "helped is not led"},
         {"claim": "I helped with the audit.", "evidence": {"e1": "I helped with the audit in May."}, "verdict": "supported"},
         {"claim": "The shop opens at nine.", "evidence": {"page": "The shop is in Leeds."}, "verdict": "insufficient", "domain": "general"}]
TEXT = "".join(json.dumps(line) + "\n" for line in LINES)
SEAL = {"name": "kim-1", "author": "Kim", "claims": 3, "sha256": fingerprint(TEXT)}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """A repository with a frozen release and one committed seal."""
    for path, body in {"benchmark/sealed.jsonl": json.dumps(SEAL) + "\n", "releases/v9.json": json.dumps({"code": {"approaches": code_id("approaches")}})}.items():
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(body, "utf-8")
    state = {"uncommitted": [], "seals": json.dumps(SEAL) + "\n"}
    monkeypatch.setattr(sealed, "git", lambda *args: state["seals"] if args == ("show", "HEAD:benchmark/sealed.jsonl") else None)
    monkeypatch.setattr(sealed, "provenance", lambda module: {"created_at": "2027-01-01T00:00:00+00:00", "commit": "abc", "code": {"module": module, "id": code_id(module)}, "uncommitted": state["uncommitted"]})
    return tmp_path, state


def opened(root, text=TEXT, systems=("C", "A")):
    ready = models(grounding=reader(agrees), conflict=lambda _: True)
    ready.conflict.__dict__["name"] = "conflict"
    return unseal("kim-1", text, ready, "v9", root, systems)


def test_the_author_hears_about_every_line_that_is_not_complete():
    assert [c["citations"] for c in read(TEXT)] == [["e1"], ["e1"], ["page"]]
    wrong = ['{"claim": "x"', json.dumps(LINES[0] | {"verdict": "false"}), json.dumps(LINES[0] | {"citations": ["e9"]}), json.dumps({"claim": "", "evidence": {}, "verdict": "supported"}), json.dumps(LINES[1] | {"label": 1}), json.dumps(LINES[2]), json.dumps(LINES[2]), "[]"]
    with pytest.raises(Refused) as problem:
        read("\n".join(wrong))
    said = str(problem.value).splitlines()
    assert [line.split(":")[0] for line in said] == ["line 1", "line 2", "line 3", "line 4", "line 4", "line 5", "line 7", "line 8"]
    with pytest.raises(Refused, match="no claims"):
        read("\n\n")


def test_a_mail_program_may_change_the_line_endings_and_nothing_else():
    assert fingerprint(TEXT.replace("\n", "\r\n")) == fingerprint(TEXT) != fingerprint(TEXT.replace("May", "June"))


def test_one_run_with_every_claim_and_every_answer_in_it(repo):
    root, _ = repo
    result = opened(root)
    assert [c["claim"] for c in result["claims"].values()] == [line["claim"] for line in LINES] and result["seal"] == SEAL
    assert all(set(r["rows"]) == set(result["claims"]) and r["score"]["cases"] == 3 for r in result["systems"].values())
    assert result["systems"]["A"]["score"]["false_approvals"]["count"] == 2 and result["systems"]["C"]["score"]["invalid_responses"]["count"] == 0
    with pytest.raises(Refused, match="only one run"):
        opened(root)


def test_a_run_that_breaks_off_was_still_an_opening(repo, monkeypatch):
    root, _ = repo
    monkeypatch.setattr(sealed, "make", lambda *_, **__: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        opened(root)
    assert gaps(root) == ["The sealed set kim-1 was opened and its result is not published."]


@pytest.mark.parametrize(("spoil", "why"), [
    (lambda root, state: state.update(seals=""), "No seal called kim-1 is committed"), (lambda root, state: state.update(uncommitted=["src/proofline/facts.py"]), "Commit first"),
    (lambda root, state: (root / "releases/v9.json").write_text('{"code": {"approaches": "older"}}', "utf-8"), "not the frozen code"),
    (lambda root, state: (root / "releases/v9.json").unlink(), "not the frozen code"),
])
def test_nothing_is_opened_too_early(repo, spoil, why):
    spoil(*repo)
    with pytest.raises(Refused, match=why):
        opened(repo[0])
    assert not (repo[0] / sealed.OPENINGS).exists()


def test_another_file_does_not_pass_for_the_sealed_one(repo):
    with pytest.raises(Refused, match="not the file"):
        opened(repo[0], TEXT.replace("contradicted", "supported"))


def test_the_gate_wants_the_result_whole_and_as_it_was_sealed(repo):
    root, _ = repo
    assert gaps(root) == []                                 # nothing was opened, so nothing is owed
    result = json.loads(json.dumps(opened(root, systems=sealed.SYSTEMS)))

    def publish(edit=lambda r: None):
        changed = json.loads(json.dumps(result))
        edit(changed)
        path = root / "runs/sealed/kim-1.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(changed), "utf-8")
        return " ".join(gaps(root))
    assert publish() == ""
    assert "belongs to another seal" in publish(lambda r: r["seal"].update(sha256="x"))
    assert "is not complete" in publish(lambda r: r["claims"].pop("kim-1-2")) and "is not complete" in publish(lambda r: r["systems"].pop("B")) and "is not complete" in publish(lambda r: r["systems"]["C"]["rows"].pop("kim-1-1"))
    assert "does not have the score" in publish(lambda r: r["claims"]["kim-1-1"].update(verdict="supported"))


def test_a_private_set_leaves_counts_and_no_sentence(repo):
    root, state = repo
    private = SEAL | {"private": True}
    state["seals"] = json.dumps(private) + "\n"
    (root / sealed.SEALS).write_text(state["seals"], "utf-8")
    result = json.loads(json.dumps(opened(root, systems=sealed.SYSTEMS)))
    assert "audit" not in json.dumps(result) and result["systems"]["C"]["score"]["cases"] == 3
    path = root / "runs/sealed/kim-1.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(result), "utf-8")
    assert gaps(root) == []
    path.write_text(json.dumps(result | {"claims": {"kim-1-1": LINES[0]}}), "utf-8")
    assert "sealed as private" in gaps(root)[0]
