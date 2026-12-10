from typing import Annotated

from fastapi import APIRouter, Path, Request

from api import flows
from api import schemas as s
from api.deps import SessionDep, client_ip, hold, request_id, today
from api.errors import ApiError
from api.responses import SESSION, errors

router = APIRouter(prefix="/jobs", tags=["Jobs"])

JobId = Annotated[str, Path(description="A job post's id, from the state.")]


@router.delete(
    "/{job_id}",
    operation_id="removeJob",
    summary="Remove a job post",
    description="Removes a job post. Its label is remembered: the chat gets a note that it was "
    "removed, and a question about it gets a fixed reply with no model call.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409),
)
def remove_job(request: Request, entry: SessionDep, job_id: JobId) -> s.AppState:
    up = entry.uploads
    with hold(entry):
        if up.job_by_id(job_id) is None:
            raise ApiError(404, "not_found", "Not found.")
        up.remove_job(job_id)
        flows.settle(entry, request_id(request))
        return flows.state(entry, client_ip(request), today(request))


@router.post(
    "/{job_id}/match",
    operation_id="retryMatch",
    summary="Retry a failed match",
    description="Matches the resume against this job post again, after a match failed (the "
    "fit row has an `error`). The score is worked out by code from the new match.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409),
)
def retry_match(request: Request, entry: SessionDep, job_id: JobId) -> s.AppState:
    up = entry.uploads
    with hold(entry):
        if up.job_by_id(job_id) is None:
            raise ApiError(404, "not_found", "Not found.")
        up.retry_match(job_id)
        flows.settle(entry, request_id(request))
        return flows.state(entry, client_ip(request), today(request))
