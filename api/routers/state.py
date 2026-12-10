from fastapi import APIRouter, Request

from api import flows
from api import schemas as s
from api.deps import SessionDep, client_ip, today
from api.responses import SESSION, errors

router = APIRouter(tags=["Files"])


@router.get(
    "/state",
    operation_id="getState",
    summary="The whole screen",
    description="Everything the screen shows, in one reply: the resume and job posts with "
    "their forms, files waiting on a question, failed files, each job's score card with "
    "skill-by-skill proof (best first), removed job labels, the limits left this hour, and "
    "the app's fixed limits. Every change returns this same shape.",
    response_model=s.AppState,
    responses=errors(*SESSION),
)
def get_state(request: Request, entry: SessionDep) -> s.AppState:
    return flows.state(entry, client_ip(request), today(request))
