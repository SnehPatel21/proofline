import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread

import pytest

from fakes import Scripted
from proofline.llm import BudgetExceeded, ModelError, Ollama, OpenAICompatible, Session


def test_budget_stops_calls():
    s = Session(Scripted(lambda *_: "ok"), max_calls=2, store=None)
    s.complete("a", "1")
    s.complete("a", "2")
    with pytest.raises(BudgetExceeded):
        s.complete("a", "3")


def test_replay_needs_the_same_input_seed_and_settings(tmp_path):
    provider = Scripted(lambda *_: "ok")
    s = Session(provider, store=tmp_path / "x.db")
    assert not s.complete("a", "1").replayed and s.complete("a", "1").replayed
    assert not s.complete("a", "1", seed=2).replayed
    provider.temperature = 0.9
    assert not s.complete("a", "1").replayed
    assert not Session(provider, store=tmp_path / "x.db", replay=False).complete("a", "1").replayed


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
            self.send_header("Content-Length", str(len(data)))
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


def test_failures_are_model_errors(endpoint):
    endpoint["status"] = 500
    with pytest.raises(ModelError, match="HTTP 500"):
        Ollama(host=endpoint["url"]).complete("s", "u", None, 1)
    endpoint["status"], endpoint["reply"] = 200, b"<html>"
    with pytest.raises(ModelError, match="did not return JSON"):
        Ollama(host=endpoint["url"]).complete("s", "u", None, 1)
    with pytest.raises(ModelError):
        Ollama(host="http://127.0.0.1:9", timeout=2).complete("s", "u", None, 1)
