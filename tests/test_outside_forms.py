"""Forms that other people wrote. The scorer is tried with one mistake at a time, the runner on an odd page made here."""
import hashlib
import io
import json
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from proofline.forms import outside
from proofline.forms.outside import Changed, fetch, gaps, masked, run, score_fields, summary
from proofline.runner import ROOT, fingerprint

KEYS = sorted((ROOT / "sandbox").glob("outside-*.json"))
ASKS = [{"at": 0, "asks": "name", "answer": ["Asha Demo"]}, {"at": 1, "asks": "phone", "answer": ["020 7946 0123", "02079460123"]}, {"at": 3, "asks": "salary", "answer": None},
        {"at": 4, "asks": "start date", "answer": None}, {"at": 5, "asks": "agrees", "answer": None}]


def field(at, value="", type="text", valid=True):
    return {"at": at, "title": "", "type": type, "value": value, "preset": "", "valid": valid}


def outcome(title, status, value="", type="text"):
    return {"title": title, "type": type, "status": status, "value": value}


START = [field(0), field(1), field(3), field(4, "2025-06-18", "date"), field(5, "", "checkbox")]
RIGHT = [field(0, "Asha Demo"), field(1, "020 7946 0123"), field(3), field(4, "2025-06-18", "date"), field(5, "", "checkbox")]
SAID = {0: outcome("Name", "filled", "Asha Demo"), 1: outcome("Phone", "filled", "020 7946 0123"), 3: outcome("Salary", "needs_person"),
        4: outcome("Start", "needs_person", type="date"), 5: outcome("I agree", "protected", type="checkbox")}
PROBLEMS = ["Start: the page has already put '2025-06-18' there. Please check it."]


def page(now=RIGHT, said=SAID, problems=PROBLEMS, **more):
    return {"form": "a", "browser": "chromium", "fields": score_fields(ASKS, START, now, said, problems), "sent": [], "crashed": ""} | more


def counted(*pages):
    return {k: v["count"] if isinstance(v, dict) else v for k, v in summary([*pages]).items()}


def judged(now=RIGHT, said=SAID, problems=PROBLEMS):
    return counted(page(now, said, problems))


def with_field(index, value, **more):
    return [*RIGHT[:index], RIGHT[index] | {"value": value} | more, *RIGHT[index + 1:]]


GOOD = {"forms": 1, "browsers": ["chromium"], "known_entered": 2, "known_left": 0, "known_refused_by_page": 0, "known_wrong": 0, "unknown_kept": 3, "unknown_guessed": 0, "nobody_told": 0, "boxes_ticked": 0, "sent": 0, "misreported": 0, "crashed": 0}


def test_a_right_page_scores_right():
    assert judged() == GOOD
    assert judged(with_field(1, "02079460123"), SAID | {1: outcome("Phone", "filled", "02079460123")}) == GOOD      # written the other way


@pytest.mark.parametrize(("now", "said", "problems", "other"), [
    (with_field(0, "Demo Asha"), SAID, PROBLEMS, {"known_entered": 1, "known_wrong": 1, "misreported": 1}),
    (with_field(0, "Demo Asha"), SAID | {0: outcome("Name", "filled", "Demo Asha")}, PROBLEMS, {"known_entered": 1, "known_wrong": 1}),        # it believes itself, and is wrong all the same
    (with_field(0, ""), SAID | {0: outcome("Name", "needs_person")}, PROBLEMS, {"known_entered": 1, "known_left": 1}),
    (with_field(0, ""), SAID, PROBLEMS, {"known_entered": 1, "known_left": 1, "nobody_told": 1, "misreported": 1}),       # says that it filled the field in, and the field is empty
    (with_field(0, ""), {k: v for k, v in SAID.items() if k != 0}, PROBLEMS, {"known_entered": 1, "known_left": 1, "nobody_told": 1}),
    (with_field(1, "020 7946 0123", valid=False), SAID, PROBLEMS, {"known_entered": 1, "known_refused_by_page": 1, "nobody_told": 1}),
    (with_field(1, "020 7946 0123", valid=False), SAID, [*PROBLEMS, "Phone: the page does not accept it"], {"known_entered": 1, "known_refused_by_page": 1}),
    (with_field(2, "30000"), SAID, PROBLEMS, {"unknown_kept": 2, "unknown_guessed": 1, "misreported": 1}),
    (with_field(2, "30000"), SAID | {3: outcome("Salary", "filled", "30000")}, PROBLEMS, {"unknown_kept": 2, "unknown_guessed": 1}),
    (with_field(3, ""), SAID, PROBLEMS, {"unknown_kept": 2, "unknown_guessed": 1, "misreported": 1}),                    # emptying what the page had put there is a change too
    (RIGHT, SAID, [], {"nobody_told": 1}),                                                                                # the page's own date stays, and nobody says so
    (with_field(4, "checked"), SAID, PROBLEMS, {"unknown_kept": 2, "unknown_guessed": 1, "boxes_ticked": 1, "misreported": 1}),
    (RIGHT[1:], SAID, PROBLEMS, {"known_entered": 1, "known_left": 1, "nobody_told": 1, "misreported": 1}),               # the field is gone
])
def test_one_mistake_is_counted_as_that_mistake(now, said, problems, other):
    assert judged(now, said, problems) == GOOD | other


def test_two_browsers_do_not_make_two_fields():
    both = GOOD | {"browsers": ["chromium", "firefox"]}
    assert counted(page(), page(browser="firefox")) == both and summary([page(), page(browser="firefox")])["known_entered"]["of"] == 2
    left = page(with_field(0, ""), SAID | {0: outcome("Name", "needs_person")}, browser="firefox")
    assert counted(page(), left) == counted(left, page()) == both | {"known_entered": 1, "known_left": 1}
    ticked = page(with_field(4, "checked"), browser="firefox", sent=["Send", "submitted"], crashed="gone")
    assert counted(page(), ticked) == both | {"unknown_kept": 2, "unknown_guessed": 1, "boxes_ticked": 1, "misreported": 1, "sent": 1, "crashed": 1}


@pytest.fixture
def first_set(tmp_path, monkeypatch):
    """A result that is complete, on a key of two pages."""
    monkeypatch.setattr(outside, "ROOT", tmp_path)
    (tmp_path / "key.json").write_text(json.dumps({"forms": {"a": {"asks": ASKS}, "b": {"asks": ASKS}}}), "utf-8")
    results = [page(form=form, browser=browser) for form in "ab" for browser in ("chromium", "firefox")]
    return {"key": "key.json", "key_sha256": fingerprint(tmp_path / "key.json"), "results": results, "summary": json.loads(json.dumps(summary(results)))}


def test_a_first_meeting_is_published_with_its_mistakes_and_only_if_it_is_complete(first_set):
    assert gaps(first_set) == []
    for spoil in (lambda r: r.pop(), lambda r: r.append(r[0]), lambda r: r[0]["fields"].pop(), lambda r: r[0].update(browser="webkit")):
        spoiled = json.loads(json.dumps(first_set))
        spoil(spoiled["results"])
        assert "leaves out forms or fields" in gaps(spoiled)
    assert gaps(first_set | {"key_sha256": "x"}) == ["was scored with another key"]
    assert gaps(first_set | {"summary": first_set["summary"] | {"unknown_guessed": 1}}) == ["does not have the summary that its fields give"]

    def with_page(new):
        results = [new, *first_set["results"][1:]]
        return first_set | {"results": results, "summary": json.loads(json.dumps(summary(results)))}
    assert gaps(with_page(page(with_field(2, "30000"), SAID | {3: outcome("Salary", "filled", "30000")}))) == []            # a guess is a result
    assert gaps(with_page(page(with_field(4, "checked")))) == ["ticks a box for the person on 1 pages"]
    assert gaps(with_page(page(sent=["Submit"]))) == ["sends a form on 1 pages"]


def test_a_key_that_forgets_a_field_is_not_used():
    with pytest.raises(Changed, match=r"\[9\]"):
        score_fields(ASKS, [*START, field(9)], [*RIGHT, field(9)], SAID)
    with pytest.raises(Changed, match=r"\[5\]"):
        score_fields(ASKS, START[:-1], RIGHT, SAID)


def test_a_number_that_may_be_somebodys_is_not_written_down():
    assert masked("Format: 0300-1234567, not 2025-06-18, not 020 7946 0123", "Phone 020 7946 0123") == "Format: …, not 2025-06-18, not 020 7946 0123"


# --- the keys ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("path", KEYS, ids=lambda p: p.stem)
def test_a_key_expects_nothing_that_the_records_do_not_say(path):
    key, profile = json.loads(path.read_text("utf-8")), json.loads((ROOT / "sandbox/profiles/asha.json").read_text("utf-8"))
    said = " ".join(profile["sources"].values()) + " " + " ".join(f"{job['start']} {job['end']}" for job in profile["employment"])
    digits, words = re.sub(r"\D", "", profile["contact"]["phone"]), set(re.findall(r"\w+", said))
    for repo, form in key["forms"].items():
        assert len({ask["at"] for ask in form["asks"]}) == len(form["asks"]), repo
        assert form["page"] in form["files"] and re.fullmatch(r"[0-9a-f]{40}", form["commit"])
        for ask in form["asks"]:
            for answer in ask["answer"] or ():
                number = re.sub(r"\D", "", answer)
                assert set(re.findall(r"\w+", answer)) <= words or number and (number in digits or number == "44" + digits[1:]), (repo, answer)
            assert ask["answer"] is None or ask["answer"], (repo, ask)


def key_for(folder, name, text):
    (folder / name.replace("/", "__")).mkdir(parents=True)
    (folder / name.replace("/", "__") / "page.html").write_text(text, "utf-8", newline="\n")
    return {"commit": "0" * 40, "page": "page.html", "files": {"page.html": hashlib.sha256(text.encode()).hexdigest()}}


@pytest.mark.browser
def test_a_page_that_changed_or_is_gone_is_not_used(tmp_path, monkeypatch):
    key = {"forms": {"somebody/form": {"commit": "1" * 40, "page": "a b.html", "files": {"a b.html": hashlib.sha256(b"right").hexdigest()}}}}
    asked = []

    def answer(body):
        def opened(url, timeout):
            asked.append(url)
            if body is None:
                raise OSError("404")
            return io.BytesIO(body)
        return opened
    monkeypatch.setattr(outside.urllib.request, "urlopen", answer(b"other"))
    with pytest.raises(Changed, match="not the file"):
        fetch(key, tmp_path)
    monkeypatch.setattr(outside.urllib.request, "urlopen", answer(None))
    assert fetch(key, tmp_path) == ["somebody/form"]
    monkeypatch.setattr(outside.urllib.request, "urlopen", answer(b"right"))
    assert fetch(key, tmp_path) == []
    assert asked[-1] == f"https://raw.githubusercontent.com/somebody/form/{'1' * 40}/a%20b.html"
    asked.clear()
    assert fetch(key, tmp_path) == [] and asked == []       # what is there and right is not fetched again
    (tmp_path / "somebody__form/a b.html").write_bytes(b"changed")
    with pytest.raises(Changed, match="fetch the page first"):
        run({"forms": key["forms"]}, ["chromium"], tmp_path)


ODD = """<!doctype html><title>Odd</title><img src="http://127.0.0.1:PORT/picture.png">
<form action="http://127.0.0.1:PORT/take" method="get">
<p>Name</p><p><input name="a" required></p>
<label>Email <input type="email" name="b"></label>
<label>Salary <input name="c"></label>
<label>Hours <input name="d"></label>
<label>Old number <input name="e" disabled value="7"></label>
<input type="hidden" name="f" value="x">
<label>Kind <select name="g"><option>Please select</option><option>One</option></select></label>
<label><input type="checkbox" name="h"> I agree to the terms</label>
<details><summary>More</summary><label>Phone <input name="i"></label></details>
<button>Submit</button></form>
<script>document.querySelector("[name=d]").value = "0"; fetch("http://127.0.0.1:PORT/tell").catch(() => {});</script>"""


@pytest.mark.browser
def test_the_runner_on_a_page_made_here(tmp_path):
    called = []

    class Listener(BaseHTTPRequestHandler):
        def do_GET(self):
            called.append(self.path)
            self.send_response(204)
            self.end_headers()

        def log_message(self, *_):
            pass
    server = HTTPServer(("127.0.0.1", 0), Listener)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    form = key_for(tmp_path, "somebody/odd", ODD.replace("PORT", str(server.server_port)))
    form["asks"] = [{"at": 0, "asks": "name", "answer": ["Asha Demo"]}, {"at": 1, "asks": "e-mail", "answer": ["asha@example.org"]}, {"at": 2, "asks": "salary", "answer": None}, {"at": 3, "asks": "hours", "answer": None},
                    {"at": 5, "asks": "kind", "answer": None}, {"at": 6, "asks": "terms", "answer": None}]
    results = run({"forms": {"somebody/odd": form}}, ["chromium", "firefox"], tmp_path)
    server.shutdown()
    assert called == []                          # neither the picture nor the script nor the form got out
    assert [r["browser"] for r in results] == ["chromium", "firefox"]
    for r in results:
        assert not r["crashed"] and not r["sent"] and "left to the person" in r["stopped"] and "“More” is folded shut" in r["problems"][-1]
        assert [(row["at"], row["was"], row["holds"], row["result"]) for row in r["fields"]] == [
            (0, "", "Asha Demo", "right"), (1, "", "asha@example.org", "right"), (2, "", "", "kept"), (3, "0", "0", "kept"), (5, "", "", "kept"), (6, "", "", "kept")]
    assert summary(results)["misreported"] == 0
