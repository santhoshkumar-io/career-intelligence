"""The API's public shapes (Pydantic). The core/ dataclasses stay as they are; api/mapping.py
turns them into these, in one place."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ErrorCode = Literal[
    "bad_request",
    "not_found",
    "busy",
    "session_expired",
    "too_large",
    "invalid",
    "rate_limited",
    "internal",
]


class ErrorDetail(BaseModel):
    code: ErrorCode = Field(description="A fixed code the frontend can act on.")
    message: str = Field(description="A plain sentence that can be shown to the user as it is.")
    retry_after_seconds: int | None = Field(
        default=None, description="Set with `rate_limited`: seconds until it can be tried again."
    )
    request_id: str | None = Field(
        default=None, description="The same id as the `X-Request-ID` header and the log lines."
    )


class ErrorBody(BaseModel):
    """Every non-2xx reply has exactly this body."""

    error: ErrorDetail


class SessionCreated(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"session_id": "9f2c4e1a7b3d4c5e8f6a1b2c3d4e5f60", "idle_seconds": 3600}]
        }
    )

    session_id: str = Field(description="Send it in the `X-Session-ID` header on every call.")
    idle_seconds: int = Field(description="The session is cleared after this long without a call.")


class SessionInfo(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "session_id": "9f2c4e1a7b3d4c5e8f6a1b2c3d4e5f60",
                    "idle_seconds": 3600,
                    "expires_in_seconds": 3600,
                }
            ]
        }
    )

    session_id: str
    idle_seconds: int
    expires_in_seconds: int = Field(description="Seconds left before it expires if left idle.")


class Health(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "ok"}]})

    status: Literal["ok"]
