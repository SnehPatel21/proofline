"""Run history in one SQLite file. Move to Postgres when more than one machine has to write."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class KeyReused(ValueError):
    """The same idempotency key arrived with different content."""


class RunStore:
    def __init__(self, path: Path | str) -> None:
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("""create table if not exists runs (
            id text primary key, key text not null unique, payload text not null, payload_hash text not null,
            status text not null, created_at text not null, finished_at text, result text, error text)""")
        self._db.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")

    def submit(self, key: str, payload: dict[str, Any]) -> tuple[dict[str, Any], bool]:
        """Returns the run and whether it is new. The unique key settles two simultaneous retries."""
        body = json.dumps(payload, sort_keys=True)
        digest = hashlib.sha256(body.encode()).hexdigest()
        with self._lock:
            made = self._db.execute("insert into runs (id, key, payload, payload_hash, status, created_at) values (?, ?, ?, ?, 'queued', ?) "
                                    "on conflict (key) do nothing", (uuid.uuid4().hex, key, body, digest, self._now())).rowcount == 1
            self._db.commit()
            row = self._db.execute("select * from runs where key = ?", (key,)).fetchone()
        if row["payload_hash"] != digest:
            raise KeyReused("This idempotency key was already used with different content.")
        return self._public(row), made

    def update(self, run_id: str, status: str, result: dict[str, Any] | None = None, error: str | None = None) -> None:
        done = self._now() if status in ("finished", "failed") else None
        with self._lock:
            self._db.execute("update runs set status = ?, result = ?, error = ?, finished_at = ? where id = ?",
                             (status, json.dumps(result) if result else None, error, done, run_id))
            self._db.commit()

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._db.execute("select * from runs where id = ?", (run_id,)).fetchone()
        return self._public(row) if row else None

    def unfinished(self) -> list[dict[str, Any]]:
        """Runs a restart interrupted. They are started again from the beginning."""
        with self._lock:
            rows = self._db.execute("select * from runs where status in ('queued', 'running') order by created_at").fetchall()
        return [self._public(r) for r in rows]

    @staticmethod
    def _public(row: sqlite3.Row) -> dict[str, Any]:
        return {"id": row["id"], "status": row["status"], "request": json.loads(row["payload"]), "created_at": row["created_at"],
                "finished_at": row["finished_at"], "result": json.loads(row["result"]) if row["result"] else None, "error": row["error"]}

    def close(self) -> None:
        self._db.close()
