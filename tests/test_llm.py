import json
import math
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from fakes import Scripted
from proofline.llm import (
    BriefGuardian,
    Budget,
    BudgetExceeded,
    Guardian,
    ModelError,
    Ollama,
    OpenAICompatible,
    Session,
)


def test_one_budget_covers_both_models():
    budget = Budget(2)
    first, second = (Session(Scripted(lambda *_: "ok"), budget, store=None) for _ in range(2))
    first.complete("a", "1")
    second.complete("a", "2")
    with pytest.raises(BudgetExceeded):
        first.complete("a", "3")


def test_replay_needs_the_same_input_seed_and_settings(tmp_path):
    provider = Scripted(lambda *_: "ok")
    s = Session(provider, store=tmp_path / "x.db")
    assert not s.complete("a", "1").replayed and s.complete("a", "1").replayed
    assert not s.complete("a", "1", seed=2).replayed
    provider.temperature = 0.9
    assert not s.complete("a", "1").replayed
    assert not Session(provider, store=tmp_path / "x.db", replay=False).complete("a", "1").replayed


def test_threads_share_the_store_and_the_budget(tmp_path):
    s = Session(Scripted(lambda system, user, schema: user), Budget(150), store=tmp_path / "x.db")
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(lambda n: s.complete("a", str(n)).text, range(150))) == [str(n) for n in range(150)]
        assert all(r.replayed for r in pool.map(lambda n: s.complete("a", str(n)), range(150)))
    assert s.budget.used == 150


@pytest.fixture
def endpoint():
    """A local HTTP server that records the request and returns what the test asks for."""
    seen: dict = {"reply": {}, "status": 200}

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            seen["path"], seen["auth"] = self.path, self.headers.get("Authorization")
            seen["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            data = seen["reply"] if isinstance(seen["reply"], bytes) else json.dumps(seen["reply"]).encode()
            self.send_response(seen["status"])
            self.send_header("Content-Length", str(len(data) + seen.get("missing", 0)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    seen["url"] = f"http://127.0.0.1:{server.server_port}"
    yield seen
    server.shutdown()


TOOL = [{"name": "t", "description": "d", "parameters": {"type": "object"}}]


def test_both_adapters_return_the_same_shape(endpoint, monkeypatch):
    monkeypatch.setenv("PROOFLINE_API_KEY", "secret")
    endpoint["reply"] = {"message": {"content": "", "tool_calls": [{"function": {"name": "t", "arguments": {"a": 1}}}]}, "eval_count": 3}
    local = Ollama(host=endpoint["url"]).complete("s", "u", None, 7, TOOL)
    assert endpoint["path"] == "/api/chat" and endpoint["body"]["options"]["seed"] == 7
    endpoint["reply"] = {"choices": [{"message": {"content": None, "tool_calls": [{"function": {"name": "t", "arguments": '{"a": 1}'}}]}}],
                         "usage": {"completion_tokens": 3}}
    hosted = OpenAICompatible("m", endpoint["url"] + "/v1/").complete("s", "u", None, 7, TOOL)
    assert endpoint["path"] == "/v1/chat/completions" and endpoint["auth"] == "Bearer secret"
    assert json.loads(local.text) == json.loads(hosted.text) == {"calls": [{"tool": "t", "args": {"a": 1}}], "text": ""}
    assert local.usage["completion"] == hosted.usage["completion"] == 3


def test_grounding_adapter_sends_documents_as_roles_and_keeps_the_reasoning(endpoint):
    endpoint["reply"] = {"message": {"thinking": "Rationale: fine.", "content": "<score> no </score>"}}
    out = Guardian(host=endpoint["url"]).complete("groundedness", json.dumps({"documents": {"e1": "A."}, "text": "B."}), None, 1)
    roles = [(m["role"], m["content"]) for m in endpoint["body"]["messages"]]
    assert roles == [("system", "groundedness"), ("document e1", "A."), ("assistant", "B.")] and endpoint["body"]["think"] is True
    assert out.text == "Rationale: fine.\n<score> no </score>"


def token(text, **others):
    return {"token": text, "logprob": 0.0, "top_logprobs": [{"token": word, "logprob": math.log(p)} for word, p in others.items()]}


def test_the_short_answer_is_the_same_question_with_the_probability_of_each_answer(endpoint):
    question = json.dumps({"documents": {"e1": "A."}, "text": "B."})
    endpoint["reply"] = {"message": {"content": "<score> no </score>"}}
    Guardian(host=endpoint["url"]).complete("groundedness", question, None, 1)
    full = endpoint["body"]
    endpoint["reply"]["logprobs"] = [token("<score", yes=0.5), {"token": ">"}, token(" no", **{" no": 0.75, " yes": 0.125, "No": 0.0625, " maybe": 0.0625}), token(" yes", **{" yes": 1.0})]
    out = json.loads(BriefGuardian(host=endpoint["url"]).complete("groundedness", question, None, 1).text)
    assert out == {"text": "<score> no </score>", "risk": pytest.approx(0.125), "fine": pytest.approx(0.8125)}
    brief = endpoint["body"]
    assert (brief["think"], full["think"]) == (False, True) and brief["messages"] == full["messages"] and brief["options"]["num_predict"] < 20
    assert brief["options"]["num_ctx"] == full["options"]["num_ctx"] and brief["truncate"] is False


@pytest.mark.parametrize("sent", [{}, {"logprobs": None}, {"logprobs": []}, {"logprobs": [token("<score")]}])
def test_an_endpoint_without_probabilities_gives_no_short_answer(endpoint, sent):
    endpoint["reply"] = {"message": {"content": "<score> no </score>"}, **sent}
    out = json.loads(BriefGuardian(host=endpoint["url"]).complete("groundedness", json.dumps({"documents": {}, "text": "B."}), None, 1).text)
    assert out["fine"] == out["risk"] == 0


def test_unreadable_probabilities_are_an_error(endpoint):
    endpoint["reply"] = {"message": {"content": "<score> no </score>"}, "logprobs": [{"token": " no", "top_logprobs": [{"token": " no"}]}]}
    with pytest.raises(ModelError, match="probabilities"):
        BriefGuardian(host=endpoint["url"]).complete("groundedness", json.dumps({"documents": {}, "text": "B."}), None, 1)


def test_failures_are_model_errors(endpoint):
    endpoint["status"] = 500
    with pytest.raises(ModelError, match="HTTP 500"):
        Ollama(host=endpoint["url"]).complete("s", "u", None, 1)
    endpoint["status"], endpoint["reply"] = 200, b"<html>"
    with pytest.raises(ModelError, match="did not return JSON"):
        Ollama(host=endpoint["url"]).complete("s", "u", None, 1)
    with pytest.raises(ModelError):
        Ollama(host="http://127.0.0.1:9", timeout=2).complete("s", "u", None, 1)


def test_a_prompt_that_does_not_fit_is_refused_and_never_cut(endpoint):
    """Ollama drops the oldest documents of a long prompt unless it is told not to. The proof was in the first one."""
    endpoint["reply"] = {"message": {"content": "{}"}}
    Ollama(host=endpoint["url"]).complete("s", "u", None, 1)
    chat = endpoint["body"]
    Guardian(host=endpoint["url"]).complete("groundedness", json.dumps({"documents": {"e1": "A."}, "text": "B."}), None, 1)
    for body in (chat, endpoint["body"]):
        assert body["truncate"] is False and body["shift"] is False
    assert chat["options"]["num_ctx"] == endpoint["body"]["options"]["num_ctx"]     # another size would reload the model on every switch
    for said in ("request (6774 tokens) exceeds the available context size (4096 tokens), try increasing it", "the prompt is longer than the context length currently available"):
        endpoint["status"], endpoint["reply"] = 400, {"error": said}
        with pytest.raises(ModelError, match="longer than the model can read"):
            Ollama(host=endpoint["url"]).complete("s", "u", None, 1)


CALL = {"function": {"name": "t", "arguments": "{not json"}}


@pytest.mark.parametrize(("reply", "missing"), [
    ({"error": "model is loading"}, 0),           # a failure reported with status 200
    ({"error": {"message": "quota"}, "choices": []}, 0),
    ({"choices": []}, 0),
    ({"choices": [{"finish_reason": "content_filter"}]}, 0),
    ({"message": None}, 0),
    ({}, 0),
    ([], 0),
    ({"choices": [{"message": {"tool_calls": [CALL]}}], "message": {"tool_calls": [CALL]}}, 0),
    ({"choices": [{"message": {"tool_calls": [{}]}}], "message": {"tool_calls": [{}]}}, 0),
    ({"message": {"content": "cut off"}}, 500),   # the connection closes before the promised length
])
def test_a_reply_without_an_answer_is_an_error_and_never_an_answer(endpoint, reply, missing):
    endpoint["reply"], endpoint["missing"] = reply, missing
    for adapter in (Ollama(host=endpoint["url"]), OpenAICompatible("m", endpoint["url"])):
        with pytest.raises(ModelError):
            adapter.complete("s", "u", None, 1, TOOL)
    if "message" not in reply or not reply["message"] or missing:
        with pytest.raises(ModelError):
            Guardian(host=endpoint["url"]).complete("groundedness", json.dumps({"documents": {}, "text": "B."}), None, 1)
