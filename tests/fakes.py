"""Scripted models. Tests never call a real one."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from proofline.llm import ModelError, Models, Reply, Session, prompt


class Scripted:
    """Answers by calling `answer(system, user, schema)`. A returned exception is raised."""
    name = "scripted"
    temperature = 0.0

    def __init__(self, answer: Callable[..., Any]) -> None:
        self._answer = answer
        self.asked: list[str] = []

    def complete(self, system, user, schema, seed, tools=None):
        self.asked.append(user)
        value = self._answer(system, user, schema)
        if isinstance(value, Exception):
            raise value
        return Reply(value if isinstance(value, str) else json.dumps(value), 5.0, {"prompt": 10, "completion": 5})


def session(answer, **options) -> Session:
    return Session(Scripted(answer), store=None, **options)


def broken(*_: Any) -> ModelError:
    return ModelError("connection refused")


def reply(follows: bool, sentences: str = "", why: str = "Because.", disputed: str = "") -> str:
    """What Granite Guardian writes, in its own layout."""
    return (f"Okay I need to check the response.\n\nRelevant_sentences: {sentences}\n\nRationale: {why}\n\nClaim_error_span: {disputed or '[None]'}"
            f"\n\nSince there is {'no ' if follows else 'a '}risk associated, the score is {'no' if follows else 'yes'}.\n<score> {'no' if follows else 'yes'} </score>")


def reader(decide: Callable[[dict[str, str], str], Any], overstated: Callable[[dict[str, str], str], Any] | None = None,
           objected: Callable[[dict[str, str], str, str], Any] | None = None) -> Callable[..., Any]:
    """Turns `decide(documents, text)` into a grounding model. Its second question is answered by `overstated`, by default with "no, it does not",
    and an objection by `objected(documents, text, objection)`, by default with "the record answers it"."""
    before, after = prompt("objection-v1").strip().split("{objection}")

    def answer(system, user, schema):
        request = json.loads(user)
        if system == "groundedness":
            return decide(request["documents"], request["text"])
        if system == prompt("overstates-v1").strip():
            return (overstated or agrees)(request["documents"], request["text"])
        assert system.startswith(before) and system.endswith(after)
        return objected(request["documents"], request["text"], system[len(before):-len(after)]) if objected else agrees(request["documents"], request["text"])
    return answer


def agrees(documents: dict[str, str], text: str) -> str:
    """Approves everything and points at every source sentence."""
    return reply(True, " ".join(body for name, body in documents.items() if name.startswith("e")))


def scorer(fine: Callable[[str, str], Any]) -> Callable[..., Any]:
    """Turns `fine(question, text)` into the grounding model that answers with its score alone. `question` is "read", "overstates" or the objection."""
    before, after = prompt("objection-v1").strip().split("{objection}")

    def answer(system, user, schema):
        question = "read" if system == "groundedness" else "overstates" if system == prompt("overstates-v1").strip() else system[len(before):-len(after)]
        value = fine(question, json.loads(user)["text"])
        return value if isinstance(value, Exception) else {"text": "", "fine": value, "risk": 1 - value}
    return answer


def models(chat: Callable[..., Any] = broken, grounding: Callable[..., Any] = broken, conflict: Callable[[str], bool] | None = None, brief: Callable[..., Any] | None = None) -> Models:
    return Models(session(chat), session(grounding), conflict, session(brief) if brief else None)
