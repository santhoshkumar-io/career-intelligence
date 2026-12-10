"""One error shape for every non-2xx reply (decision 0015):

    {"error": {"code": "...", "message": "...", "retry_after_seconds": null, "request_id": "..."}}

Messages shown to users come from core/ unchanged. An unexpected exception becomes a plain 500:
its text never reaches the client, and only its class name reaches the log.
"""

import logging
import math

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from api.schemas import ErrorCode

log = logging.getLogger("api")

INTERNAL = "Something went wrong on our side. Please try again."
NOT_FOUND = "Not found."
BAD_REQUEST = "This request isn't valid."
STATUS_CODE: dict[int, ErrorCode] = {
    400: "bad_request",
    404: "not_found",
    405: "bad_request",
    409: "busy",
    410: "session_expired",
    413: "too_large",
    422: "invalid",
    429: "rate_limited",
}


class ApiError(Exception):
    """An expected failure, sent as the one error shape."""

    def __init__(
        self,
        status: int,
        code: ErrorCode,
        message: str,
        retry_after: float | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.retry_after = None if retry_after is None else max(1, math.ceil(retry_after))


def request_id(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)


def error_response(
    request: Request,
    status: int,
    code: ErrorCode,
    message: str,
    retry_after: int | None = None,
) -> JSONResponse:
    rid = request_id(request)
    headers = {"X-Request-ID": rid} if rid else {}
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    body = {
        "error": {
            "code": code,
            "message": message,
            "retry_after_seconds": retry_after,
            "request_id": rid,
        }
    }
    return JSONResponse(body, status_code=status, headers=headers)


def _validation_message(exc: RequestValidationError) -> str:
    """A plain sentence naming the fields, with no echo of what was sent."""
    names = []
    for err in exc.errors():
        loc = [str(p) for p in err.get("loc", ()) if p not in ("body", "query", "path", "header")]
        names.append(".".join(loc) or "request")
    fields = ", ".join(dict.fromkeys(names))
    return f"This request isn't valid. Check: {fields}."


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        return error_response(request, exc.status, exc.code, exc.message, exc.retry_after)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(request, 422, "invalid", _validation_message(exc))

    def too_large(request: Request) -> JSONResponse | None:
        if getattr(request.state, "too_large", False):  # set by api/body_limit.py
            from api.body_limit import TOO_LARGE

            return error_response(request, 413, "too_large", TOO_LARGE)
        return None

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if (big := too_large(request)) is not None:
            return big
        code = STATUS_CODE.get(exc.status_code)
        if code is None:
            return error_response(request, 500, "internal", INTERNAL)
        message = NOT_FOUND if exc.status_code == 404 else BAD_REQUEST
        return error_response(request, exc.status_code, code, message)

    @app.exception_handler(Exception)
    async def internal(request: Request, exc: Exception) -> JSONResponse:
        if (big := too_large(request)) is not None:
            return big
        # The class name only: an exception's text can hold file or resume content.
        log.error("internal error: %s (request %s)", type(exc).__name__, request_id(request))
        return error_response(request, 500, "internal", INTERNAL)
