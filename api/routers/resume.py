from fastapi import APIRouter, Request

from api import flows
from api import schemas as s
from api.deps import SessionDep, client_ip, hold, request_id, today
from api.errors import ApiError
from api.responses import SESSION, errors

router = APIRouter(prefix="/resume", tags=["Resume"])


@router.post(
    "/replacement",
    operation_id="answerReplacement",
    summary='Answer "Replace your current resume?"',
    description="When `state.pending_resume` is set: `accept: true` makes it the resume (the "
    "chat is cleared and the job posts are matched again), `accept: false` keeps the current "
    "one.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409, 422),
)
def answer_replacement(
    request: Request, entry: SessionDep, body: s.ReplacementAnswer
) -> s.AppState:
    up = entry.uploads
    with hold(entry):
        if up.pending_resume is None:
            raise ApiError(404, "not_found", "Not found.")
        if body.accept:
            up.replace_resume()
        else:
            up.keep_current_resume()
        flows.settle(entry, request_id(request))
        return flows.state(entry, client_ip(request), today(request))


@router.delete(
    "",
    operation_id="removeResume",
    summary="Remove the resume",
    description="Removes the resume (and one waiting on a question). The chat is cleared; job "
    "posts stay.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409),
)
def remove_resume(request: Request, entry: SessionDep) -> s.AppState:
    up = entry.uploads
    with hold(entry):
        if up.resume is None and up.pending_resume is None:
            raise ApiError(404, "not_found", "Not found.")
        up.remove_resume()
        flows.settle(entry, request_id(request))
        return flows.state(entry, client_ip(request), today(request))
