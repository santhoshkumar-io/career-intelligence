import asyncio
from typing import Annotated

from fastapi import APIRouter, File, Path, Request, UploadFile

from api import flows, mapping, sse
from api import schemas as s
from api.deps import BUSY, SessionDep, client_ip, hold, request_id, today
from api.errors import ApiError
from api.progress import Progressor
from api.responses import SESSION, errors
from core import limits, usage
from core.upload import Upload, check_job_count

router = APIRouter(tags=["Files"])

FileId = Annotated[str, Path(description="A file's id, from the state.")]
NOTHING_SENT = "Choose a resume or at least one job post."

UPLOAD_DESCRIPTION = """
Upload a resume and/or job posts in one go: `resume` (0 or 1 file) and `jobs` (0 to 5 files),
PDF or .txt, under 5 MB each. Every file offered uses one of the 30 uploads per hour for this
address; a file that fails on our side (OpenAI unreachable, a timeout) gets its slot back.

Code checks every file first (type, size, real file type, length, copies, the right box). Then
the forms are filled and each job post is matched against the resume, all at once.

Problems with single files are **not** HTTP errors: they come back in `report` with a 200,
because the rest of the batch still went through. Too many job posts refuses the whole batch
(422 `too_many_jobs`) and uses no slots.

**Streaming.** With `Accept: text/event-stream` the reply is a stream of Server-Sent Events:

| Event | Data | When |
| --- | --- | --- |
| `progress` | `ProgressEvent` | each step of each file (see below) |
| `scored` | `ScoredEvent` | a job post's score card, as soon as it can be worked out |
| `done` | `UploadResult` | the end: the report and the whole state (always the one to keep) |
| `error` | `ErrorBody` | only if something unexpected breaks mid-stream |

A file's `progress` stages, in order: `checked` → `form_done` → `matched` (job posts only) →
one of `kept`, `ask`, `removed` or `failed`.

Without that header the reply is the `UploadResult` as one JSON body.
"""

SSE_EXAMPLE = (
    "event: progress\n"
    'data: {"file_id": "4be1…", "name": "backend.txt", "box": "jobs", '
    '"stage": "checked", "message": null}\n\n'
    "event: scored\n"
    'data: {"job_id": "4be1…", "name": "backend.txt", "card": {"total": 72.5, …}, '
    '"matches": […]}\n\n'
    "event: done\n"
    'data: {"report": {"resume": [], "errors": [], "skipped": []}, "state": {…}}\n\n'
)


def _rate_limited(entry, ip: str, rid: str, wait: float) -> ApiError:
    usage.refused("upload", entry.uploads.session_id, rid)  # V12: logged and tagged
    return ApiError(429, "rate_limited", limits.uploads_refused(wait), retry_after=wait)


@router.post(
    "/files",
    operation_id="uploadFiles",
    summary="Upload a resume and job posts",
    description=UPLOAD_DESCRIPTION,
    response_model=s.UploadResult,
    responses={
        200: {
            "description": "The report and the whole state, as JSON or as a stream of events.",
            "content": {
                "text/event-stream": {
                    "schema": {"type": "string"},
                    "example": SSE_EXAMPLE,
                }
            },
        },
        **errors(*SESSION, 409, 413, 422, 429),
    },
)
async def upload_files(
    request: Request,
    entry: SessionDep,
    # Typed without `| None` so Swagger shows file pickers; both are optional (default None).
    resume: Annotated[UploadFile, File(description="Your resume: one PDF or .txt file.")] = None,  # type: ignore[assignment]  # noqa: E501
    jobs: Annotated[
        list[UploadFile], File(description="Up to 5 job posts: PDF or .txt files.")
    ] = None,  # type: ignore[assignment]
):
    rid, ip, day = request_id(request), client_ip(request), today(request)
    resume_up = Upload(resume.filename or "resume", await resume.read()) if resume else None
    job_ups = [Upload(f.filename or "job post", await f.read()) for f in jobs or []]
    count = len(job_ups) + (resume_up is not None)
    if count == 0:
        raise ApiError(422, "invalid", NOTHING_SENT)
    if not entry.lock.acquire(blocking=False):
        raise ApiError(409, "busy", BUSY)
    try:
        wait = limits.uploads.take(ip, count)  # every file offered counts (V9)
        if wait is not None:
            raise _rate_limited(entry, ip, rid, wait)
        up = entry.uploads
        blocked = check_job_count(up.job_slots_used(), len(job_ups)) if job_ups else None
        if blocked:
            limits.uploads.refund(ip, count)  # nothing was read: nothing counts
            raise ApiError(422, "too_many_jobs", blocked)
    except BaseException:
        entry.lock.release()
        raise

    def run(emit: sse.Emit | None) -> s.UploadResult:
        on_event = None
        if emit is not None:
            new_id = resume_up.id if resume_up else None
            on_event = Progressor(up, new_id, day, emit)
        report = up.offer(resume_up, job_ups, on_event=on_event, request_id=rid)
        flows.give_back_failed_slots(entry, ip)
        if report.blocked:  # can't happen after the check above; kept as v1 had it
            limits.uploads.refund(ip, count)
        flows.settle(entry, rid)
        return s.UploadResult(
            report=mapping.report(report), state=flows.state(entry, ip, day)
        )

    if sse.wants_stream(request):
        return sse.stream(
            lambda emit: emit("done", run(emit)), entry.lock.release, rid
        )
    try:
        return await asyncio.to_thread(run, None)
    finally:
        entry.lock.release()


@router.post(
    "/files/{file_id}/retry",
    operation_id="retryFile",
    summary="Retry a failed file",
    description="Tries again to read a file whose form couldn't be filled (it is in "
    "`state.failed`). Uses one upload slot, given back if it fails on our side again.",
    response_model=s.UploadResult,
    responses=errors(*SESSION, 404, 409, 429),
)
def retry_file(request: Request, entry: SessionDep, file_id: FileId) -> s.UploadResult:
    rid, ip, day = request_id(request), client_ip(request), today(request)
    up = entry.uploads
    with hold(entry):
        if not any(f.upload.id == file_id for f in up.failed):
            raise ApiError(404, "not_found", "Not found.")
        wait = limits.uploads.take(ip, 1)
        if wait is not None:
            raise _rate_limited(entry, ip, rid, wait)
        report = up.retry_failed(file_id, request_id=rid)
        flows.give_back_failed_slots(entry, ip)
        flows.settle(entry, rid)
        return s.UploadResult(report=mapping.report(report), state=flows.state(entry, ip, day))


@router.delete(
    "/files/{file_id}",
    operation_id="dropFailedFile",
    summary="Drop a failed file",
    description="Removes a file whose form couldn't be filled, instead of retrying it. Frees "
    "its job post slot.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409),
)
def drop_failed_file(request: Request, entry: SessionDep, file_id: FileId) -> s.AppState:
    up = entry.uploads
    with hold(entry):
        if not any(f.upload.id == file_id for f in up.failed):
            raise ApiError(404, "not_found", "Not found.")
        up.drop_failed(file_id)
        return flows.state(entry, client_ip(request), today(request))


@router.get(
    "/files/{file_id}/text",
    operation_id="getFileText",
    summary="What the app read from a file",
    description="The plain text the app read from a kept file: the resume, a resume waiting "
    "on a question, a job post, or a file waiting on \"Is this…?\".",
    response_model=s.FileText,
    responses=errors(*SESSION, 404),
)
def get_file_text(entry: SessionDep, file_id: FileId) -> s.FileText:
    up = entry.uploads
    files = [up.resume, up.pending_resume, *up.jobs, *(u.file for u in up.unsure)]
    found = next((f for f in files if f is not None and f.id == file_id), None)
    if found is None:
        raise ApiError(404, "not_found", "Not found.")
    return s.FileText(
        file_id=found.id, name=found.name, words=len(found.text.split()), text=found.text
    )


@router.post(
    "/unsure/{file_id}",
    operation_id="answerUnsure",
    summary='Answer "Is this your resume?" / "Is this a job post?"',
    description="For a file in `state.unsure`: `keep: true` keeps it in the box it was put "
    "in (and matches it), `keep: false` removes it.",
    response_model=s.AppState,
    responses=errors(*SESSION, 404, 409, 422),
)
def answer_unsure(
    request: Request, entry: SessionDep, file_id: FileId, body: s.UnsureAnswer
) -> s.AppState:
    rid = request_id(request)
    up = entry.uploads
    with hold(entry):
        if not any(u.file.id == file_id for u in up.unsure):
            raise ApiError(404, "not_found", "Not found.")
        if body.keep:
            up.confirm_unsure(file_id)
        else:
            up.reject_unsure(file_id)
        flows.settle(entry, rid)
        return flows.state(entry, client_ip(request), today(request))
