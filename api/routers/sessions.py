from fastapi import APIRouter, Request, Response

from api.deps import SessionDep, hold, store
from api.responses import SESSION, errors
from api.schemas import SessionCreated, SessionInfo
from core.session import IDLE_SECONDS

router = APIRouter(prefix="/sessions", tags=["Sessions"])


@router.post(
    "",
    status_code=201,
    operation_id="createSession",
    summary="Start a session",
    description="Creates an empty session for one browser tab and returns its id. Send the id "
    "in the `X-Session-ID` header on every other call. The session and all its files and chat "
    "are cleared after 1 hour without a call.",
    response_model=SessionCreated,
    responses=errors(),
)
def create_session(request: Request) -> SessionCreated:
    entry = store(request).create()
    return SessionCreated(session_id=entry.id, idle_seconds=IDLE_SECONDS)


@router.get(
    "/current",
    operation_id="getSession",
    summary="Check the session",
    description="Returns the session and how long it has left if left idle. Any call, this one "
    "included, resets the idle time.",
    response_model=SessionInfo,
    responses=errors(*SESSION),
)
def get_session(request: Request, entry: SessionDep) -> SessionInfo:
    return SessionInfo(
        session_id=entry.id,
        idle_seconds=IDLE_SECONDS,
        expires_in_seconds=store(request).expires_in(entry),
    )


@router.delete(
    "/current",
    status_code=204,
    operation_id="deleteSession",
    summary="Start over",
    description="Clears the session at once: its files, scores, chat and search pieces. The "
    "rate limits are per address, so starting over doesn't reset them.",
    response_class=Response,
    responses=errors(*SESSION, 409),
)
def delete_session(request: Request, entry: SessionDep) -> Response:
    with hold(entry):
        store(request).drop(entry.id)
    return Response(status_code=204)
