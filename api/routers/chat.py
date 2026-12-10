import asyncio

from fastapi import APIRouter, Request

from api import schemas as s
from api import sse
from api.deps import BUSY, SessionDep, client_ip, request_id, today
from api.errors import ApiError
from api.mapping import MAX_QUESTION_CHARS
from api.responses import SESSION, errors
from core import limits, usage
from core.models import Answer

router = APIRouter(prefix="/chat", tags=["Chat"])

BLANK = "Type a question first."

ASK_DESCRIPTION = f"""
Ask a question about fit, skill gaps, experience or interview prep. GPT answers only from the
files' facts; code checks every quoted proof line against the resume and drops the ones it
can't find (`not_checked` counts them). Lists and tables in the answer are built by code.

Each question uses one of the 100 questions per hour for this address. A refused question
(429) is not saved, so the client can keep it in the box. Blank questions and questions over
{MAX_QUESTION_CHARS:,} characters get 422.

`job_id` is the job picked on the screen (null: all jobs). A job named in the question wins.

**Streaming.** With `Accept: text/event-stream` the reply is a stream of Server-Sent Events:

| Event | Data | When |
| --- | --- | --- |
| `delta` | `DeltaEvent` | the next piece of the answer text |
| `done` | `Answer` | the finished answer: proof lines checked, lists, table, flags |
| `error` | `ErrorBody` | only if something unexpected breaks mid-stream |

A fixed reply (off-topic, a removed job, "Which job?", nothing uploaded yet) arrives as one
`delta` then `done`. A model failure is not an HTTP error: it is a normal `done` whose answer
has `error` set, with a plain message.

Without that header the reply is the finished `Answer` as one JSON body.
"""

SSE_EXAMPLE = (
    "event: delta\n"
    'data: {"text": "Your strongest match is "}\n\n'
    "event: delta\n"
    'data: {"text": "Data Engineer at Acme."}\n\n'
    "event: done\n"
    'data: {"answer": "Your strongest match is Data Engineer at Acme.", '
    '"question_type": "compare", "proof_lines": [], "table": […], …}\n\n'
)


@router.get(
    "/messages",
    operation_id="getChat",
    summary="The chat so far",
    description="User messages, finished answers (with proof lines, lists, table and flags) "
    "and notes from the app, oldest first. A new resume clears the chat; a removed job adds a "
    "note.",
    response_model=s.ChatHistory,
    responses=errors(*SESSION),
)
def get_chat(entry: SessionDep) -> s.ChatHistory:
    entry.chat.sync(entry.uploads)
    return s.ChatHistory(
        messages=[
            s.ChatMessage(role=m.role, text=m.text, answer=m.answer, note=m.note)
            for m in list(entry.chat.messages)
        ]
    )


@router.post(
    "/messages",
    operation_id="askQuestion",
    summary="Ask a question",
    description=ASK_DESCRIPTION,
    response_model=Answer,
    responses={
        200: {
            "description": "The finished answer, as JSON or as a stream of events.",
            "content": {"text/event-stream": {"schema": {"type": "string"},
                                              "example": SSE_EXAMPLE}},
        },
        **errors(*SESSION, 404, 409, 422, 429),
    },
)
async def ask_question(request: Request, entry: SessionDep, body: s.Question):
    rid, ip, day = request_id(request), client_ip(request), today(request)
    question = body.question.strip()
    if not question:
        raise ApiError(422, "invalid", BLANK)
    if len(question) > MAX_QUESTION_CHARS:
        raise ApiError(
            422,
            "invalid",
            f"Questions can be up to {MAX_QUESTION_CHARS:,} characters. "
            f"This one has {len(question):,}.",
        )
    up, chat = entry.uploads, entry.chat
    if body.job_id is not None and up.job_by_id(body.job_id) is None:
        raise ApiError(404, "not_found", "Not found.")
    if not entry.lock.acquire(blocking=False):
        raise ApiError(409, "busy", BUSY)
    try:
        wait = limits.questions.take(ip)  # V9: checked before any work; never refunded
        if wait is not None:
            usage.refused("question", up.session_id, rid)
            raise ApiError(
                429, "rate_limited", limits.questions_refused(wait), retry_after=wait
            )
    except BaseException:
        entry.lock.release()
        raise

    def run(emit: sse.Emit | None) -> Answer:
        chat.sync(up)
        for piece in chat.ask_stream(question, body.job_id, up, day, request_id=rid):
            if emit is not None:
                emit("delta", s.DeltaEvent(text=piece))
        return chat.messages[-1].answer

    if sse.wants_stream(request):
        return sse.stream(lambda emit: emit("done", run(emit)), entry.lock.release, rid)
    try:
        return await asyncio.to_thread(run, None)
    finally:
        entry.lock.release()
