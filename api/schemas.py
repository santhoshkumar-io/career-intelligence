"""The API's public shapes (Pydantic). The core/ dataclasses stay as they are; api/mapping.py
turns them into these, in one place."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from core.models import Answer, JobForm, ResumeForm, SkillMatch

ErrorCode = Literal[
    "bad_request",
    "too_many_jobs",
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


# ---------- V15: files, forms and scores ----------

Box = Literal["resume", "jobs"]


class KeptFile(BaseModel):
    """A file the app has read and kept, with the form GPT filled from it (no full text: see
    `GET /files/{file_id}/text`)."""

    id: str = Field(description="The file's id: the same file always gets the same id.")
    name: str
    words: int = Field(description="Words read from the file.")
    label: str | None = Field(
        default=None,
        description="Job posts only: a fixed name such as \"Data Engineer at Acme\", kept "
        "while the job is kept.",
    )
    form: ResumeForm | JobForm | None


class UnsureFile(BaseModel):
    """The word check and GPT disagree on what this file is: ask the user."""

    file: KeptFile
    box: Box = Field(description="The box the file was put in.")
    question: str = Field(description='"Is this your resume?" or "Is this a job post?"')
    reason: str = Field(description="GPT's reason for what it thinks the file is.")


class FailedFile(BaseModel):
    """A file whose form couldn't be filled (for example OpenAI was unreachable). Retry it or
    drop it."""

    file_id: str
    name: str
    box: Box
    message: str


class ScoreCard(BaseModel):
    """Worked out by code from the saved skill matches, never by GPT."""

    total: float = Field(description="Out of 100: always must + nice + years_points.")
    must: float = Field(description="Out of `must_points` (60).")
    nice: float = Field(description="Out of `nice_points` (20).")
    years_points: float = Field(description="Out of `years_points_max` (20).")
    must_points: int
    nice_points: int
    years_points_max: int
    your_years: float
    years_needed: int | None = Field(description="null when the job post states none.")
    missing: list[str]
    partly: list[str]
    not_checked: list[str] = Field(
        description="Skills counted as missing because their proof line wasn't found in the "
        "resume, or proved nothing on its own."
    )
    notes: list[str]


class FitRow(BaseModel):
    """One job post's fit: its score card and skill-by-skill matches, or why it has none."""

    job_id: str
    label: str
    card: ScoreCard | None
    matches: list[SkillMatch]
    error: str | None = Field(description="Set when matching failed: retry with POST "
                              "/jobs/{job_id}/match.")


class RemovedJob(BaseModel):
    job_id: str
    label: str


class Limits(BaseModel):
    """What's left this hour for the caller's address."""

    uploads_left: int
    uploads_per_hour: int
    questions_left: int
    questions_per_hour: int


class Constants(BaseModel):
    max_job_posts: int
    max_file_mb: int
    allowed_types: list[str]
    max_words_resume: int
    max_words_job: int
    max_question_chars: int
    must_points: int
    nice_points: int
    years_points: int


class AppState(BaseModel):
    """The whole screen in one reply. Every change returns it, so the client never guesses."""

    resume: KeptFile | None
    pending_resume: KeptFile | None = Field(
        description='A new resume waiting on "Replace your current resume?".'
    )
    jobs: list[KeptFile]
    unsure: list[UnsureFile]
    failed: list[FailedFile]
    fit: list[FitRow] = Field(description="Best score first. Empty until there is a resume and "
                              "a job post.")
    removed_jobs: list[RemovedJob]
    limits: Limits
    constants: Constants


class UploadReport(BaseModel):
    """Messages about single files. These are not HTTP errors: the rest of the batch still
    went through."""

    resume: list[str] = Field(description="Problems with the resume (show as errors).")
    errors: list[str] = Field(description="Job posts that couldn't be read or filled "
                              "(show as errors).")
    skipped: list[str] = Field(description="Copies and files in the wrong box (show as "
                               "warnings).")


class UploadResult(BaseModel):
    report: UploadReport
    state: AppState


class FileText(BaseModel):
    file_id: str
    name: str
    words: int
    text: str = Field(description="The plain text the app read from the file.")


class UnsureAnswer(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"keep": True}]})

    keep: bool = Field(description="true: yes, keep it in its box. false: remove it.")


class ReplacementAnswer(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"accept": True}]})

    accept: bool = Field(description="true: replace the current resume. false: keep it.")


# ---------- V15: upload progress events (Server-Sent Events) ----------

Stage = Literal["checked", "form_done", "matched", "kept", "ask", "removed", "failed"]


class ProgressEvent(BaseModel):
    """`event: progress`: one step for one file. Stages in order: checked → form_done →
    matched (job posts) → kept | ask | removed | failed."""

    file_id: str
    name: str
    box: Box
    stage: Stage
    message: str | None = Field(description="For removed and failed files: why. For a failed "
                                "match: its error.")


class ScoredEvent(BaseModel):
    """`event: scored`: a job post's score card, as soon as its match is done. The final
    state in `done` is always the one to keep."""

    job_id: str
    name: str
    card: ScoreCard
    matches: list[SkillMatch]


# ---------- V16: chat ----------


class Question(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"question": "Which job fits me best?", "job_id": None}]
        }
    )

    question: str = Field(description="Up to 2,000 characters.")
    job_id: str | None = Field(
        default=None,
        description="The job picked in the screen's job picker, or null for all jobs. A job "
        "named in the question wins over this.",
    )


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    answer: Answer | None = Field(
        description="Assistant messages: the finished answer with its proof lines, lists, "
        "table and flags."
    )
    note: bool = Field(
        description='true for a note from the app ("X was removed."), shown as a small '
        "line, not a chat bubble."
    )


class ChatHistory(BaseModel):
    messages: list[ChatMessage]


class DeltaEvent(BaseModel):
    """`event: delta`: the next piece of the answer text."""

    text: str
