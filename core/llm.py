"""The only place that builds OpenAI clients (decision 0007).

- One sync client for the whole app, built on first use and rebuilt only if the key changes.
- One async client per event loop: an async connection pool belongs to the loop that made it,
  so a client from one `asyncio.run(...)` can't be used in the next (decision 0010).
- Every call gets a 30-second time limit and the SDK's own retries, by kind of call:
  `upload` (forms, match, embeddings) retries 2 times, `chat` (sorter, answer) 1 time.
  The SDK backs off between tries, and never retries a refused key.

No web framework here, and nothing here logs any text.
"""

import asyncio
import threading
from typing import Any, Literal

import openai

from core import config

Kind = Literal["upload", "chat"]


class NoKey(Exception):
    """There is no OPENAI_API_KEY. Callers turn this into their own plain message."""


_lock = threading.Lock()
_sync: openai.OpenAI | None = None
_sync_key: str | None = None
_async: dict[int, tuple[asyncio.AbstractEventLoop, str, openai.AsyncOpenAI]] = {}
# Tests only: an httpx2 transport (for example httpx2.MockTransport) every new client uses.
_transport: Any = None
_async_transport: Any = None


def _key() -> str:
    key = config.api_key()
    if not key:
        raise NoKey
    return key


def _options(kind: Kind) -> dict[str, Any]:
    return {"max_retries": config.RETRIES[kind], "timeout": config.TIMEOUT}


def client(kind: Kind = "upload") -> openai.OpenAI:
    """The shared sync client, with this kind's retries and time limit."""
    global _sync, _sync_key
    key = _key()
    with _lock:
        if _sync is None or _sync_key != key:
            http = None
            if _transport is not None:
                import httpx2

                http = httpx2.Client(transport=_transport)
            _sync = openai.OpenAI(api_key=key, http_client=http, timeout=config.TIMEOUT)
            _sync_key = key
        base = _sync
    return base.with_options(**_options(kind))


def async_client(kind: Kind = "upload") -> openai.AsyncOpenAI:
    """The async client for the running event loop, with this kind's retries and time limit."""
    key = _key()
    loop = asyncio.get_running_loop()
    with _lock:
        for loop_id, (old, _, _) in list(_async.items()):
            if old.is_closed():
                del _async[loop_id]  # its pool died with its loop
        found = _async.get(id(loop))
        if found is None or found[0] is not loop or found[1] != key:
            http = None
            if _async_transport is not None:
                import httpx2

                http = httpx2.AsyncClient(transport=_async_transport)
            found = (loop, key, openai.AsyncOpenAI(api_key=key, http_client=http))
            _async[id(loop)] = found
        base = found[2]
    return base.with_options(**_options(kind))


async def close_async() -> None:
    """Close the running loop's async client. Call at the end of each `asyncio.run(...)`."""
    loop = asyncio.get_running_loop()
    with _lock:
        found = _async.pop(id(loop), None)
    if found is not None and found[0] is loop:
        await found[2].close()


def use_transport(sync: Any = None, async_: Any = None) -> None:
    """Tests: make every new client send its requests through these transports. Resets the
    cached clients. `use_transport()` with no arguments goes back to the real network."""
    global _sync, _sync_key, _transport, _async_transport
    with _lock:
        _transport, _async_transport = sync, async_
        _sync, _sync_key = None, None
        _async.clear()
