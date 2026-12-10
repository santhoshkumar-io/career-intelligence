"""OpenAPI documentation for error replies: every route lists each error status it can return,
with the one error shape and an example."""

from typing import Any

from api.schemas import ErrorBody

_EXAMPLES: dict[int, tuple[str, str, str, int | None]] = {
    400: ("The request is malformed.", "bad_request", "This request isn't valid.", None),
    404: ("No such file or job in this session.", "not_found", "Not found.", None),
    409: (
        "Another change is running for this session.",
        "busy",
        "Another change is still running. Please wait for it to finish.",
        None,
    ),
    410: (
        "The session id is unknown or expired (1 hour idle). Create a new session.",
        "session_expired",
        "Your session was cleared after 1 hour without activity. "
        "Please upload your files again.",
        None,
    ),
    413: (
        "The request body is over 32 MB.",
        "too_large",
        "The upload is too large. Send at most 32 MB at once.",
        None,
    ),
    422: (
        "Validation failed.",
        "invalid",
        "This request isn't valid. Check: question.",
        None,
    ),
    429: (
        "The upload or question limit for this address was reached. See `Retry-After`.",
        "rate_limited",
        "You've reached 100 questions this hour. Try again in 12 minutes.",
        720,
    ),
    500: (
        "Something unexpected broke. The message never includes details.",
        "internal",
        "Something went wrong on our side. Please try again.",
        None,
    ),
}


def errors(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """`responses=` for a route: the given statuses plus 500, each with the error shape."""
    out: dict[int | str, dict[str, Any]] = {}
    for status in (*statuses, 500):
        description, code, message, retry = _EXAMPLES[status]
        out[status] = {
            "model": ErrorBody,
            "description": description,
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": code,
                            "message": message,
                            "retry_after_seconds": retry,
                            "request_id": "3f9a1c2b7d4e",
                        }
                    }
                }
            },
        }
        if status == 429:
            out[status]["headers"] = {
                "Retry-After": {
                    "description": "Seconds to wait before trying again.",
                    "schema": {"type": "integer"},
                }
            }
    return out


SESSION = (400, 410)  # every route that needs the X-Session-ID header
