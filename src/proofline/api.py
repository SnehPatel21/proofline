"""HTTP interface.

    proofline serve            http://127.0.0.1:8000, with the interface described at /docs

When the site has been built with `NEXT_PUBLIC_API=same-origin npm run build`, the same address serves its pages.

Texts sent to /verify, /rewrite and /documents are used for that request. They reach neither the database, nor the reply
cache that command line runs use, nor the log. Use synthetic data anyway: this is a development tool.
"""
from __future__ import annotations

import asyncio
import json
import logging
import mimetypes
import os
import threading
import time
import uuid
from collections.abc import AsyncIterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import __version__
from .approaches import APPROACHES, uses_model
from .documents import Unreadable, read_pdf
from .engine import verify
from .evidence import read
from .grounding import GroundingJudge
from .llm import CHAT_MODEL, GROUNDING_MODEL, Models
from .rewrite import Rewriter
from .runner import ROOT, SPLITS, load_answers, paths, run
from .stats import compare
from .store import KeyReused, RunStore

log = logging.getLogger("proofline.http")
MAX_JSON, MAX_PDF = 128 * 1024, 5 * 1024 * 1024
OPEN_SPLITS = tuple(s for s in SPLITS if s != "test" and paths(s)[0].exists())
SITE = ROOT / "web" / "out"
# Python asks the Windows registry for these, where any installed program may have changed them. A browser refuses a
# script or a WebAssembly file that arrives under another name.
CONTENT_TYPES = {".js": "text/javascript", ".mjs": "text/javascript", ".wasm": "application/wasm"}
Text = Annotated[str, Field(min_length=1, max_length=20_000)]
Line = Annotated[str, Field(min_length=1, max_length=1_000)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolCall(Strict):
    tool: str = Field(min_length=1, max_length=100)
    args: dict[str, Any] = {}


class Grounded(Strict):
    evidence: dict[str, Text] = Field(min_length=1, max_length=20)
    citations: list[str] = Field(default=[], max_length=20, description="Source IDs the text relies on.")

    @model_validator(mode="after")
    def citations_exist(self) -> Grounded:
        if missing := set(self.citations) - set(self.evidence):
            raise ValueError(f"citations name sources that were not sent: {', '.join(sorted(missing))}")
        return self


class VerifyIn(Grounded):
    domain: Literal["resume", "keel", "general"] = "resume"
    proposal: Line | ToolCall
    judge: bool = Field(default=False, description="Let the grounding model read the claim. Without it nothing can be approved, only refuted or doubted.")


class RewriteIn(Grounded):
    line: Line


class RunIn(Strict):
    split: Literal[OPEN_SPLITS] = Field(description="The locked test split is not available over HTTP.")
    dataset_version: str
    approach: str
    trial: int = Field(default=1, ge=1, le=10)

    @model_validator(mode="after")
    def approach_exists(self) -> RunIn:
        if self.approach not in APPROACHES:
            raise ValueError(f"approach must be one of {', '.join(APPROACHES)}")
        return self


def dataset_version() -> str:
    return json.loads((ROOT / "benchmark/manifest.json").read_text("utf-8"))["dataset_version"]


def create_app(database: Path | str | None = None, models: Models | None = None, site: Path = SITE) -> FastAPI:
    database = database or os.environ.get("PROOFLINE_DB", "proofline.db")
    loading = threading.Lock()

    def loaded() -> Models:
        """The models, with one spending limit for the life of the server and no memory of what they were asked."""
        nonlocal models
        with loading:
            if models is None:
                env = os.environ
                models = Models.load(env.get("PROOFLINE_MODEL", CHAT_MODEL), env.get("PROOFLINE_GROUNDING_MODEL", GROUNDING_MODEL),
                                     env.get("PROOFLINE_BASE_URL"), int(env.get("PROOFLINE_MAX_CALLS", "1000")), store=None)
        return models

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.store = RunStore(database)
        # One worker: a local model answers one request at a time anyway.
        app.state.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="proofline-run")
        app.state.reading = asyncio.Semaphore(2)     # PDFs being read at the same time
        for unfinished in app.state.store.unfinished():
            app.state.pool.submit(execute, app.state.store, unfinished)
        yield
        app.state.pool.shutdown(wait=True, cancel_futures=True)
        app.state.store.close()

    def execute(store: RunStore, item: dict[str, Any]) -> None:
        store.update(item["id"], "running")
        request = item["request"]
        try:
            needed = loaded() if uses_model(request["approach"]) else None
            store.update(item["id"], "finished", run(request["approach"], request["split"], needed, request["trial"], progress=False))
        except Exception as problem:  # the run record is the only place this failure can be seen
            store.update(item["id"], "failed", error=f"{type(problem).__name__}: {problem}")

    app = FastAPI(title="Proofline", version=__version__, lifespan=lifespan,
                  description="Checks whether a sentence or a tool call can be defended from its evidence.")

    # Each layer wraps the ones before it, so a refused request still gets its CORS headers and its line in the log.
    @app.middleware("http")
    async def limit_size(request: Request, call_next: Any) -> Response:
        limit = MAX_PDF if request.url.path == "/documents" else MAX_JSON
        size = 0
        chunks = []
        async for chunk in request.stream():     # counted while reading, because Content-Length can be absent or wrong
            size += len(chunk)
            if size > limit:
                return Response(json.dumps({"detail": f"The request is larger than {limit // 1024} KB."}), 413, media_type="application/json")
            chunks.append(chunk)
        request._body = b"".join(chunks)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=os.environ.get("PROOFLINE_ORIGINS", "http://localhost:3000").split(","),
                       allow_methods=["GET", "POST"], allow_headers=["content-type", "idempotency-key"])

    @app.middleware("http")
    async def one_line_per_request(request: Request, call_next: Any) -> Response:
        """What a person needs to find a slow or failed request, and nothing of what was in it."""
        name, started, status = uuid.uuid4().hex[:12], time.perf_counter(), 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["x-request-id"] = name
            return response
        finally:
            log.info(json.dumps({"request": name, "method": request.method, "path": request.url.path, "status": status,
                                 "ms": round((time.perf_counter() - started) * 1000)}))

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__, "dataset_version": dataset_version()}

    @app.post("/verify")
    def verify_one(body: VerifyIn) -> dict[str, Any]:
        case = body.model_dump()
        case["citations"] = body.citations or list(body.evidence)
        return verify(case, GroundingJudge(loaded()) if body.judge else None).to_dict()

    @app.post("/rewrite")
    def rewrite(body: RewriteIn) -> dict[str, Any]:
        result = Rewriter(loaded()).run(body.line, body.evidence, body.citations or None)
        if result.error:
            raise HTTPException(503, f"The language model gave no answer: {result.error}")
        return result.to_dict()

    @app.post("/documents")
    async def documents(request: Request) -> dict[str, Any]:
        """Send a PDF as the raw request body, with the content type `application/pdf`."""
        data = await request.body()
        # A browser asks permission before it sends this type to another site's server, so a stranger's page cannot use this one.
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/pdf" or not data.startswith(b"%PDF-"):
            raise HTTPException(415, "Send a PDF as the request body, with the content type application/pdf.")
        async with request.app.state.reading:
            try:
                found = await run_in_threadpool(read_pdf, data)
            except Unreadable as reason:
                raise HTTPException(422, str(reason)) from reason
        flagged = read({"document": found.text or " "}, ["document"])
        return {**found.to_dict(), "instructions_found": [found.text[a:b] for _, a, b in flagged.instructions]}

    @app.post("/runs", status_code=202)
    def start_run(body: RunIn, request: Request, response: Response,
                  idempotency_key: Annotated[str, Header(min_length=8, max_length=200)]) -> dict[str, Any]:
        if body.dataset_version != dataset_version():
            raise HTTPException(409, f"This server has dataset version {dataset_version()}.")
        try:
            item, new = request.app.state.store.submit(idempotency_key, body.model_dump())
        except KeyReused as problem:
            raise HTTPException(409, str(problem)) from problem
        if new:
            request.app.state.pool.submit(execute, request.app.state.store, item)
        else:
            response.status_code = 200
        return {k: item[k] for k in ("id", "status", "request", "created_at")}

    def find(request: Request, run_id: str) -> dict[str, Any]:
        item = request.app.state.store.get(run_id)
        if item is None:
            raise HTTPException(404, "No run has this ID.")
        return item

    @app.get("/runs/{run_id}")
    def get_run(run_id: str, request: Request) -> dict[str, Any]:
        return find(request, run_id)

    @app.get("/runs/{run_id}/diff")
    def diff_runs(run_id: str, baseline: str, request: Request) -> dict[str, Any]:
        new, old = find(request, run_id), find(request, baseline)
        for item in (new, old):
            if item["status"] != "finished":
                raise HTTPException(409, f"Run {item['id']} is {item['status']}.")
        if new["result"]["dataset_sha256"] != old["result"]["dataset_sha256"]:
            raise HTTPException(409, "These runs used different cases.")
        groups = compare(load_answers(new["request"]["split"]), old["result"]["rows"], new["result"]["rows"])
        return {"baseline": baseline, "run": run_id, "counts": {k: len(v) for k, v in groups.items()}, "cases": groups}

    if (site / "index.html").exists():
        for ending, kind in CONTENT_TYPES.items():
            mimetypes.add_type(kind, ending)
        app.mount("/", StaticFiles(directory=site, html=True), name="site")     # last, so every route above comes first
    return app
