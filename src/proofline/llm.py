"""Model access behind one small interface. Ollama locally, or any OpenAI-compatible endpoint.

Uses urllib so the package keeps zero runtime dependencies. Raw output is kept with every result.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from importlib.resources import files
from pathlib import Path
from typing import Any, Protocol

CHAT_MODEL = "qwen3.5:4b"
GROUNDING_MODEL = "granite4.1-guardian:8b-q4_K_M"
CONTEXT = 8192      # tokens for the question and the answer together
FIRST_TRY = 640     # tokens. Of 7,199 stored answers of the grounding model the longest took 622. One that runs on is repeating itself
# Left to itself, Ollama makes a long prompt fit by dropping the oldest documents, and then answers as if it had read them all.
NEVER_CUT = {"truncate": False, "shift": False}


class ModelError(RuntimeError):
    """The endpoint gave no usable reply. Every way it can fail ends here, so an outage is never read as an answer."""


class BudgetExceeded(ModelError):
    pass


@dataclass
class Reply:
    text: str
    latency_ms: float
    usage: dict[str, int] = field(default_factory=dict)
    replayed: bool = False
    brief: bool = False         # the score alone, without reasons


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
            data = json.loads(response.read())
    except urllib.error.HTTPError as error:
        said = error.read()[:300].decode("utf-8", "replace")
        if re.search(r"context[ _](?:size|length|window)", said):
            raise ModelError("The sources are longer than the model can read in one go. Cite fewer or shorter ones.") from error
        raise ModelError(f"HTTP {error.code}: {said}") from error
    except (OSError, http.client.HTTPException) as error:    # refused, timed out or cut off half way
        raise ModelError(f"Model endpoint failed: {error or type(error).__name__}") from error
    except ValueError as error:
        raise ModelError("Model endpoint did not return JSON") from error
    if not isinstance(data, dict):
        raise ModelError("Model endpoint did not return an object")
    if data.get("error"):    # some endpoints report a failure with status 200
        raise ModelError(f"Model endpoint reported: {str(data['error'])[:300]}")
    return data


def _took(started: float, data: dict[str, Any]) -> float:
    """Milliseconds since `started`. Loading a model is the price of a first question, or of a card that is too small for
    both models at once. It is not the price of this question, so it is taken out."""
    loading = data.get("load_duration") or 0        # nanoseconds. A model that is there already reports a few milliseconds
    return (time.perf_counter() - started) * 1000 - (loading / 1e6 if loading > 1e9 else 0)


def _read(message: Any, tools: list[dict[str, Any]] | None) -> str:
    """The text of a chat message, or with tools the calls as JSON. Ollama sends arguments as an object, others as JSON text."""
    if not isinstance(message, dict):
        raise ModelError("The reply holds no message")
    text = message.get("content") or ""
    if not tools:
        return text
    try:
        calls = []
        for call in message.get("tool_calls") or []:
            args = call["function"].get("arguments") or {}
            calls.append({"tool": call["function"]["name"], "args": json.loads(args) if isinstance(args, str) else args})
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise ModelError(f"Unreadable tool call: {error!r}") from error
    return json.dumps({"calls": calls, "text": text})


@dataclass
class Ollama:
    model: str = CHAT_MODEL
    host: str = field(default_factory=lambda: os.environ.get("PROOFLINE_OLLAMA", "http://127.0.0.1:11434"))
    temperature: float = 0.2
    max_tokens: int = 900
    context: int = CONTEXT
    timeout: float = 120

    @property
    def name(self) -> str:
        return f"ollama/{self.model}"

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        started = time.perf_counter()
        body = {
            "model": self.model, "stream": False, "think": False, "keep_alive": "30m", **NEVER_CUT,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "options": {"temperature": self.temperature, "seed": seed, "num_predict": self.max_tokens, "num_ctx": self.context},
        }
        if schema is not None:
            body["format"] = schema
        if tools:
            body["tools"] = [{"type": "function", "function": tool} for tool in tools]
        data = _post(f"{self.host}/api/chat", body, {}, self.timeout)
        return Reply(_read(data.get("message"), tools), _took(started, data), {"prompt": data.get("prompt_eval_count", 0), "completion": data.get("eval_count", 0)})


@dataclass
class Guardian:
    """IBM Granite Guardian through Ollama. It takes documents as separate roles, so `user` is JSON: {"documents": {}, "text": ""}.

    `system` names the criterion. The reply keeps the reasoning, because that is where the quotes and the disputed words are.
    """
    model: str = GROUNDING_MODEL
    host: str = field(default_factory=lambda: os.environ.get("PROOFLINE_OLLAMA", "http://127.0.0.1:11434"))
    temperature: float = 0.0
    max_tokens: int = 1200
    context: int = CONTEXT
    timeout: float = 120

    @property
    def name(self) -> str:
        return f"ollama/{self.model}"

    def _ask(self, system: str, user: str, seed: int, temperature: float, limit: int, **more: Any) -> dict[str, Any]:
        request = json.loads(user)
        messages = [{"role": "system", "content": system}]
        messages += [{"role": f"document {name}", "content": text} for name, text in request["documents"].items()]
        messages += [{"role": "assistant", "content": request["text"]}]
        return _post(f"{self.host}/api/chat", {
            "model": self.model, "stream": False, "keep_alive": "30m", "messages": messages, **NEVER_CUT, **more,
            "options": {"temperature": temperature, "seed": seed, "num_predict": limit, "num_ctx": self.context},
        }, {}, self.timeout)

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        started = time.perf_counter()
        for temperature, limit in ((self.temperature, min(FIRST_TRY, self.max_tokens)), (self.temperature + 0.3, self.max_tokens)):
            data = self._ask(system, user, seed, temperature, limit, think=True)
            if data.get("done_reason") != "length":   # without randomness it can repeat one sentence until it is cut off, so that gets a second try
                break
        verdict = _read(data.get("message"), None)
        return Reply(f"{data['message'].get('thinking') or ''}\n{verdict}".strip(), _took(started, data),
                     {"prompt": data.get("prompt_eval_count", 0), "completion": data.get("eval_count", 0)})


@dataclass
class BriefGuardian(Guardian):
    """The same model and the same question, answered with the score alone. That takes a tenth of the time, and gives no reasons and no quotes.

    The reply is JSON with the probability of each answer: {"text": "<score> no </score>", "risk": 0.003, "fine": 0.997}. An endpoint
    that sends no probabilities leaves both at nought, and an answer nobody can weigh is no answer: the question is then asked in full.
    """
    max_tokens: int = 12

    def complete(self, system: str, user: str, schema: dict[str, Any] | None, seed: int, tools: list[dict[str, Any]] | None = None) -> Reply:
        started = time.perf_counter()
        data = self._ask(system, user, seed, self.temperature, self.max_tokens, think=False, logprobs=True, top_logprobs=6)
        chance = {"yes": 0.0, "no": 0.0}
        try:
            decisive = next((token for token in data.get("logprobs") or [] if token["token"].strip().lower() in chance), {"top_logprobs": []})
            for other in decisive["top_logprobs"]:
                if (word := other["token"].strip().lower()) in chance:
                    chance[word] += math.exp(other["logprob"])
        except (KeyError, TypeError, AttributeError) as error:
            raise ModelError(f"Unreadable probabilities: {error!r}") from error
        return Reply(json.dumps({"text": _read(data.get("message"), None), "risk": chance["yes"], "fine": chance["no"]}), _took(started, data),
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
        usage, choices = data.get("usage") or {}, data.get("choices")
        first = choices[0] if isinstance(choices, list) and choices else {}
        return Reply(_read(first.get("message") if isinstance(first, dict) else None, tools), (time.perf_counter() - started) * 1000,
                     {"prompt": usage.get("prompt_tokens", 0), "completion": usage.get("completion_tokens", 0)})


@dataclass
class Budget:
    """A spending limit that several sessions and threads can share."""
    limit: int = 1000
    used: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def spend(self) -> None:
        with self._lock:
            if self.used >= self.limit:
                raise BudgetExceeded(f"The limit of {self.limit} model calls was reached.")
            self.used += 1


@dataclass
class Session:
    """A provider with a call budget and a replay store keyed by the complete input and configuration.

    `store=None` keeps nothing on disk. The HTTP service uses that, because the texts it gets belong to other people.
    """
    provider: Provider
    budget: Budget = field(default_factory=Budget)
    replay: bool = True
    store: Path | None = Path(".cache/llm.db")

    def __post_init__(self) -> None:
        self._db, self._lock = None, threading.Lock()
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
        if self.replay and self._db:
            with self._lock:
                row = self._db.execute("select body from replies where key = ?", (key,)).fetchone()
            if row:
                return Reply(**{**json.loads(row[0]), "replayed": True})
        self.budget.spend()
        reply = self.provider.complete(system, user, schema, seed, tools)
        if self._db:
            with self._lock:
                self._db.execute("insert or replace into replies values (?, ?)", (key, json.dumps(
                    {"text": reply.text, "latency_ms": reply.latency_ms, "usage": reply.usage})))
                self._db.commit()
        return reply


@dataclass
class Models:
    """One model writes and picks tools, the other decides whether a text follows from its documents."""
    chat: Session
    grounding: Session
    conflict: Callable[[str], bool] | None = None   # reads an explanation: does it describe a conflict or a gap?
    brief: Session | None = None                    # the grounding model again, asked for the score alone. Without it every question is asked in full

    @property
    def names(self) -> list[str]:
        return [self.grounding.provider.name, *([self.conflict.name] if self.conflict else []), self.chat.provider.name]

    @classmethod
    def load(cls, chat: str = CHAT_MODEL, grounding: str = GROUNDING_MODEL, base_url: str | None = None, max_calls: int = 1000, replay: bool = True,
             store: Path | None = Path(".cache/llm.db")) -> Models:
        """`base_url` moves the chat model to any OpenAI-compatible endpoint. The grounding model runs on Ollama."""
        from . import nli
        budget, conflict = Budget(max_calls), nli.load()
        if conflict is None:
            print("Without the conflict model, a refusal that no rule explains is always labelled 'insufficient'.", file=sys.stderr)
        return cls(Session(OpenAICompatible(chat, base_url) if base_url else Ollama(chat), budget, replay, store),
                   Session(Guardian(grounding), budget, replay, store), conflict, Session(BriefGuardian(grounding), budget, replay, store))
