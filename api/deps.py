"""What routes ask for: the session, the caller's address, today's date, the request id, and the
one-change-at-a-time lock."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyHeader

from api.errors import ApiError
from api.store import Entry, SessionStore
from core import limits
from core.session import EXPIRED

BUSY = "Another change is still running. Please wait for it to finish."
NO_SESSION = "Send the session id from POST /api/v1/sessions in the X-Session-ID header."

# Declared as a security scheme so Swagger's Authorize button sends it on every call.
session_header = APIKeyHeader(
    name="X-Session-ID",
    scheme_name="SessionId",
    description="The id from `POST /api/v1/sessions`. One per browser tab.",
    auto_error=False,
)


def store(request: Request) -> SessionStore:
    return request.app.state.store


def get_entry(
    request: Request, session_id: Annotated[str | None, Depends(session_header)]
) -> Entry:
    if not session_id:
        raise ApiError(400, "bad_request", NO_SESSION)
    entry = store(request).get(session_id)
    if entry is None:
        raise ApiError(410, "session_expired", EXPIRED)
    return entry


SessionDep = Annotated[Entry, Depends(get_entry)]


def client_ip(request: Request) -> str:
    """The caller's address for the rate limits. Behind nginx, uvicorn's --proxy-headers sets
    it from X-Forwarded-For, trusted only from the proxy (decision 0009)."""
    return limits.key_for(request.client.host if request.client else None)


def today(request: Request) -> date:
    return date.fromtimestamp(request.app.state.store.clock())


def request_id(request: Request) -> str:
    return request.state.request_id


@contextmanager
def hold(entry: Entry) -> Iterator[None]:
    """One change per session at a time: a second one gets 409 `busy`, never waits."""
    if not entry.lock.acquire(blocking=False):
        raise ApiError(409, "busy", BUSY)
    try:
        yield
    finally:
        entry.lock.release()
