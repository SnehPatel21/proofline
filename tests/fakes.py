"""A scripted model. Tests never call a real one."""
from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from proofline.llm import ModelError, Reply, Session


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
