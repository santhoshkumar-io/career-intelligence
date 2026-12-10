"""Server-Sent Events (decision 0017).

The work behind a stream (an upload, a question) runs in **one** worker thread from start to
end. Starlette would otherwise pull each piece of a sync generator in a different thread with a
copied context, and the usage meter and the LangSmith run (context variables) would be lost
between pieces. The thread hands each event to the event loop through a queue.

If the browser goes away mid-stream, the thread still finishes, so the upload or the answer is
saved as usual. The session's change lock is held until the thread ends.
"""

import asyncio
import json
import logging
import threading
from collections.abc import AsyncIterator, Callable
from typing import Any

from fastapi import Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from api.errors import INTERNAL

log = logging.getLogger("api")

PING_SECONDS = 15  # a comment line keeps proxies from closing a quiet stream
HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}

Emit = Callable[[str, BaseModel | dict], None]


def wants_stream(request: Request) -> bool:
    return "text/event-stream" in request.headers.get("accept", "")


def event(name: str, data: BaseModel | dict) -> bytes:
    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    return f"event: {name}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n".encode()


def internal_error(request_id: str | None) -> dict[str, Any]:
    return {
        "error": {
            "code": "internal",
            "message": INTERNAL,
            "retry_after_seconds": None,
            "request_id": request_id,
        }
    }


def stream(
    work: Callable[[Emit], None], release: Callable[[], None], request_id: str | None
) -> StreamingResponse:
    """Run `work(emit)` in one thread and stream what it emits. Call from an `async def` route,
    with the session lock already held: `release` is called when the work ends."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[bytes | None] = asyncio.Queue()

    def put(item: bytes | None) -> None:
        try:
            loop.call_soon_threadsafe(queue.put_nowait, item)
        except RuntimeError:  # the server is shutting down: nobody is listening
            pass

    def run() -> None:
        try:
            work(lambda name, data: put(event(name, data)))
        except Exception as e:
            log.error("internal error in a stream: %s (request %s)", type(e).__name__, request_id)
            put(event("error", internal_error(request_id)))
        finally:
            release()
            put(None)

    threading.Thread(target=run, name="api-stream", daemon=True).start()

    async def body() -> AsyncIterator[bytes]:
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), PING_SECONDS)
            except TimeoutError:
                yield b": ping\n\n"
                continue
            if item is None:
                return
            yield item

    return StreamingResponse(body(), media_type="text/event-stream", headers=HEADERS)


def parse(text: str) -> list[tuple[str, dict]]:
    """Read an SSE body back into (event, data) pairs. Used by the tests and the API checks."""
    out = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        name, data = "message", []
        for line in block.split("\n"):
            if line.startswith("event:"):
                name = line[6:].strip()
            elif line.startswith("data:"):
                data.append(line[5:].strip())
        if data:
            out.append((name, json.loads("\n".join(data))))
    return out
