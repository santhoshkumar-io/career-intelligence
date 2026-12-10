from fastapi import APIRouter

from api.responses import errors
from api.schemas import Health

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    operation_id="getHealth",
    summary="Is the API up?",
    description="Returns `ok` when the API is serving. Makes no model call and needs no session. "
    "Used by the container health check.",
    response_model=Health,
    responses=errors(),
)
def health() -> Health:
    return Health(status="ok")
