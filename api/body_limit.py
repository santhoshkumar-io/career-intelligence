"""Refuse request bodies over 32 MB before reading them in full (V15).

The per-file limits (5 MB, the real file type, the word count) stay in core/ with their own
messages. This cap only stops one request from filling memory.
"""

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from api.errors import error_response

MAX_BODY_MB = 32
MAX_BODY_BYTES = MAX_BODY_MB * 1024 * 1024
TOO_LARGE = f"The upload is too large. Send at most {MAX_BODY_MB} MB at once."


class BodyTooLarge(Exception):
    pass


class BodyLimit:
    def __init__(self, app: ASGIApp, limit: int | None = None):
        self.app = app
        self.limit = limit or MAX_BODY_BYTES

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in ("POST", "PUT", "PATCH"):
            await self.app(scope, receive, send)
            return
        length = Headers(scope=scope).get("content-length")
        if length and length.isdigit() and int(length) > self.limit:
            from starlette.requests import Request

            response = error_response(Request(scope), 413, "too_large", TOO_LARGE)
            await response(scope, receive, send)
            return

        seen = 0

        async def counted() -> Message:
            nonlocal seen
            message = await receive()
            if message["type"] == "http.request":
                seen += len(message.get("body", b""))
                if seen > self.limit:
                    # No Content-Length (a chunked body): mark it, so the parse error that
                    # follows is answered as 413, not 400 (api/errors.py).
                    scope.setdefault("state", {})["too_large"] = True
                    raise BodyTooLarge
            return message

        await self.app(scope, counted, send)
