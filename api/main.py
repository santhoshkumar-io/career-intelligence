"""The API app (V14, decision 0015).

Run it with `uvicorn api.main:app` and **one worker only**: sessions live in this process's
memory (api/store.py), so a second worker would not see them.

`create_app(...)` takes overrides for the parts that call models, so tests and the end-to-end
run use the fakes in tests/fakes.py.
"""

import asyncio
import contextlib
import time
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import FastAPI
from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api import errors
from api.routers import health, sessions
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
    {"name": "Health", "description": "Is the API up? No session needed."},
]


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
    app.add_middleware(RequestId)
    errors.install(app)
    app.include_router(sessions.router, prefix=API_PREFIX)
    app.include_router(health.router, prefix=API_PREFIX)
    return app


app = create_app()
