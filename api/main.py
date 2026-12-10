"""The API app (V14, decision 0015).

Run it with `uvicorn api.main:app` and **one worker only**: sessions live in this process's
memory (api/store.py), so a second worker would not see them.

`create_app(...)` takes overrides for the parts that call models, so tests and the end-to-end
run use the fakes in tests/fakes.py.
"""

import asyncio
import contextlib
import json
import time
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import FastAPI
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api import errors
from api import schemas as s
from api.body_limit import BodyLimit
from api.responses import errors as errors_doc
from api.routers import chat, files, health, jobs, resume, sessions, state
from api.store import SessionStore
from core import search
from core.chat import Chat
from core.upload import Uploads

API_PREFIX = "/api/v1"
VERSION = "2.0.0"
SWEEP_SECONDS = 60

DESCRIPTION = """
Upload one resume and up to 5 job posts, get a fit score for each job worked out by code, then
ask questions about fit, skill gaps, experience and interview prep. GPT reads and explains;
Python code counts: no number in a reply comes from a model.

**Sessions.** Call `POST /api/v1/sessions` first, then send the returned id in the
`X-Session-ID` header on every call (use **Authorize** above). One session per browser tab.
It is cleared after 1 hour without a call; then every call returns `410 session_expired`, and
the client starts a new session. Only one change runs per session at a time: a second one gets
`409 busy`.

**Streaming.** Upload (`POST /files`) and questions (`POST /chat/messages`) can stream
Server-Sent Events when the request has `Accept: text/event-stream`. Without that header they
return the same final result as one JSON reply (that is what "Try it out" here uses).

**Errors.** Every non-2xx reply has one shape:

```json
{"error": {
  "code": "rate_limited",
  "message": "You've reached 100 questions this hour. Try again in 12 minutes.",
  "retry_after_seconds": 720,
  "request_id": "3f9a1c2b7d4e"
}}
```

`message` is plain text that can be shown to the user as it is. Every reply carries an
`X-Request-ID` header; the same id is in the server's log lines.
"""

TAGS = [
    {"name": "Sessions", "description": "Start, check and clear a session (one per tab)."},
    {
        "name": "Files",
        "description": "Upload a resume and job posts, follow their progress, see the whole "
        "screen's state, and answer \"Is this…?\" questions.",
    },
    {"name": "Resume", "description": "Replace or remove the resume."},
    {"name": "Jobs", "description": "Remove a job post, or retry its match."},
    {
        "name": "Chat",
        "description": "Ask about fit, skill gaps, experience and interview prep, with "
        "answers streamed and proof-checked.",
    },
    {"name": "Health", "description": "Is the API up? No session needed."},
]

# Payloads of the streamed events: listed in the schema's components so clients can generate
# types for them (the React app does, V17).
EVENT_MODELS = [s.ProgressEvent, s.ScoredEvent, s.DeltaEvent]


def _with_event_schemas(app: FastAPI) -> Callable[[], dict[str, Any]]:
    from pydantic.json_schema import models_json_schema

    def openapi() -> dict[str, Any]:
        if app.openapi_schema:
            return app.openapi_schema
        schema = FastAPI.openapi(app)
        _, extra = models_json_schema(
            [(m, "serialization") for m in EVENT_MODELS],
            ref_template="#/components/schemas/{model}",
        )
        components = schema.setdefault("components", {}).setdefault("schemas", {})
        for name, body in extra.get("$defs", {}).items():
            components.setdefault(name, body)
        # FastAPI documents its own 422 shape on routes that take parameters: use ours.
        ours = errors_doc(422)[422]
        for ops in schema["paths"].values():
            for op in ops.values():
                reply = op["responses"].get("422")
                if reply and "HTTPValidationError" in json.dumps(reply):
                    op["responses"]["422"] = {
                        "description": ours["description"],
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorBody"},
                                "example": ours["content"]["application/json"]["example"],
                            }
                        },
                    }
        if "HTTPValidationError" not in json.dumps(schema["paths"]):
            components.pop("HTTPValidationError", None)
            components.pop("ValidationError", None)
        app.openapi_schema = schema
        return schema

    return openapi


class RequestId:
    """Give every request an id, in `request.state.request_id` and the `X-Request-ID` header."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        rid = uuid.uuid4().hex[:12]
        scope.setdefault("state", {})["request_id"] = rid

        async def send_with_id(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if "x-request-id" not in headers:
                    headers["X-Request-ID"] = rid
            await send(message)

        await self.app(scope, receive, send_with_id)


def create_app(
    *,
    filler: Any = None,
    matcher: Any = None,
    embedder: Any = None,
    sorter: Any = None,
    answerer: Any = None,
    clock: Callable[[], float] = time.time,
    warm_up: bool = True,
) -> FastAPI:
    """The app. Leave the model parts as None for the real ones."""

    def make_uploads() -> Uploads:
        given = {"filler": filler, "matcher": matcher, "embedder": embedder}
        return Uploads(**{k: v for k, v in given.items() if v is not None})

    def make_chat() -> Chat:
        given = {"sorter": sorter, "answerer": answerer}
        return Chat(**{k: v for k, v in given.items() if v is not None})

    store = SessionStore(make_uploads, make_chat, clock)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if warm_up:
            search.warm_up()  # load the vector store in the background, once

        async def sweeper() -> None:
            while True:
                await asyncio.sleep(SWEEP_SECONDS)
                await asyncio.to_thread(store.sweep)

        task = asyncio.create_task(sweeper())
        try:
            yield
        finally:
            task.cancel()

    app = FastAPI(
        title="Career Intelligence Assistant API",
        version=VERSION,
        description=DESCRIPTION,
        openapi_tags=TAGS,
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        swagger_ui_parameters={"persistAuthorization": True},
        lifespan=lifespan,
    )
    app.state.store = store
    app.add_middleware(BodyLimit)  # inside RequestId, so a 413 carries the request id
    app.add_middleware(RequestId)
    errors.install(app)
    for router in (sessions, state, files, resume, jobs, chat, health):
        app.include_router(router.router, prefix=API_PREFIX)
    app.openapi = _with_event_schemas(app)  # type: ignore[method-assign]
    return app


app = create_app()
