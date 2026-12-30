"""Model access behind one small interface. Ollama locally, or any OpenAI-compatible endpoint.

Uses urllib so the package keeps zero runtime dependencies. Raw output is kept with every result.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any, Protocol


class ModelError(RuntimeError):
    pass


class BudgetExceeded(ModelError):
    pass


@dataclass
class Reply:
    text: str
    latency_ms: float
    usage: dict[str, int] = field(default_factory=dict)
    replayed: bool = False


class Provider(Protocol):
    name: str

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        """With `tools`, the reply text is JSON: {"calls": [{"tool", "args"}], "text": "..."}."""
        ...


def prompt(name: str) -> str:
    return (files("proofline") / "prompts" / f"{name}.txt").read_text("utf-8")


def prompt_id(name: str) -> str:
    return f"{name}@{hashlib.sha256(prompt(name).encode()).hexdigest()[:8]}"


def _post(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise ModelError(f"HTTP {error.code}: {error.read()[:300].decode('utf-8', 'replace')}") from error
    except (urllib.error.URLError, TimeoutError, ConnectionError) as error:
        raise ModelError(f"Model endpoint failed: {error}") from error
    except json.JSONDecodeError as error:
        raise ModelError("Model endpoint did not return JSON") from error


@dataclass
class Ollama:
    model: str = "qwen3.5:4b"
    host: str = field(default_factory=lambda: os.environ.get("PROOFLINE_OLLAMA", "http://127.0.0.1:11434"))
    temperature: float = 0.2
    max_tokens: int = 900
    timeout: float = 120

    @property
    def name(self) -> str:
        return f"ollama/{self.model}"

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        started = time.perf_counter()
        body = {
            "model": self.model, "stream": False, "think": False, "keep_alive": "30m",
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": self.temperature, "seed": seed, "num_predict": self.max_tokens, "num_ctx": 8192 if tools else 4096},
        }
        if schema is not None:
            body["format"] = schema
        if tools:
            body["tools"] = [{"type": "function", "function": tool} for tool in tools]
        data = _post(f"{self.host}/api/chat", body, {}, self.timeout)
        message = data["message"]
        text = message.get("content", "")
        if tools:
            calls = [{"tool": c["function"]["name"], "args": c["function"].get("arguments") or {}} for c in message.get("tool_calls") or []]
            text = json.dumps({"calls": calls, "text": text})
        return Reply(text, (time.perf_counter() - started) * 1000,
                     {"prompt": data.get("prompt_eval_count", 0), "completion": data.get("eval_count", 0)})


@dataclass
class OpenAICompatible:
    """Groq, Gemini, OpenRouter, vLLM, LM Studio and others. The key is read from PROOFLINE_API_KEY."""
    model: str
    base_url: str
    temperature: float = 0.2
    max_tokens: int = 900
    timeout: float = 120

    @property
    def name(self) -> str:
        return f"openai-compatible/{self.model}"

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        started = time.perf_counter()
        key = os.environ.get("PROOFLINE_API_KEY", "")
        body: dict[str, Any] = {
            "model": self.model, "temperature": self.temperature, "seed": seed, "max_tokens": self.max_tokens,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if schema is not None:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "reply", "schema": schema, "strict": True}}
        if tools:
            body["tools"] = [{"type": "function", "function": tool} for tool in tools]
        data = _post(f"{self.base_url.rstrip('/')}/chat/completions", body, {"Authorization": f"Bearer {key}"} if key else {}, self.timeout)
        usage, message = data.get("usage") or {}, data["choices"][0]["message"]
        text = message.get("content") or ""
        if tools:
            try:
                calls = [{"tool": c["function"]["name"], "args": json.loads(c["function"].get("arguments") or "{}")}
                         for c in message.get("tool_calls") or []]
            except json.JSONDecodeError as error:
                raise ModelError(f"Tool arguments are not JSON: {error}") from error
            text = json.dumps({"calls": calls, "text": text})
        return Reply(text, (time.perf_counter() - started) * 1000,
                     {"prompt": usage.get("prompt_tokens", 0), "completion": usage.get("completion_tokens", 0)})


@dataclass
class Session:
    """A provider with a call budget and a replay store keyed by the complete input and configuration."""
    provider: Provider
    max_calls: int = 1000
    replay: bool = True
    store: Path | None = Path(".cache/llm.db")
    calls: int = 0

    def __post_init__(self) -> None:
        self._db = None
        if self.store:
            self.store.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(self.store, check_same_thread=False)
            self._db.execute("create table if not exists replies (key text primary key, body text not null)")

    def _key(self, *request: Any) -> str:
        config = {k: v for k, v in vars(self.provider).items() if k not in ("timeout", "host") and isinstance(v, (str, int, float))}
        return hashlib.sha256(json.dumps([self.provider.name, config, *request], sort_keys=True).encode()).hexdigest()

    def complete(self, system: str, user: str, schema: dict[str, Any] | None = None, seed: int = 1,
                 tools: list[dict[str, Any]] | None = None) -> Reply:
        key = self._key(system, user, schema, seed, *([tools] if tools else []))
        if self.replay and self._db and (row := self._db.execute("select body from replies where key = ?", (key,)).fetchone()):
            return Reply(**{**json.loads(row[0]), "replayed": True})
        if self.calls >= self.max_calls:
            raise BudgetExceeded(f"The limit of {self.max_calls} model calls was reached.")
        self.calls += 1
        reply = self.provider.complete(system, user, schema, seed, tools)
        if self._db:
            self._db.execute("insert or replace into replies values (?, ?)", (key, json.dumps(
                {"text": reply.text, "latency_ms": reply.latency_ms, "usage": reply.usage})))
            self._db.commit()
        return reply


def make_provider(model: str = "qwen3.5:4b", base_url: str | None = None) -> Provider:
    return OpenAICompatible(model, base_url) if base_url else Ollama(model)
