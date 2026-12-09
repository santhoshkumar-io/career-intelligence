"""Fill a fixed form from a file's text with GPT (structured output, checked by Pydantic).

A bad reply is tried once more, then becomes a FormError with a plain message.
Nothing here logs file text (rule 6).
"""

from typing import Any, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from core import config, llm, usage
from core.models import JobForm, ResumeForm
from core.prompts import load

START = "<<<DOCUMENT_START>>>"
END = "<<<DOCUMENT_END>>>"
TRIES = 2  # the first try plus 1 retry (plan: "1 retry on a broken form")

BAD_SHAPE = "Couldn't fill in the details for this file. Try uploading it again."
NO_KEY = "No OpenAI API key. Add OPENAI_API_KEY to .env."
BAD_KEY = "OpenAI refused the API key. Check OPENAI_API_KEY in .env."

Form = TypeVar("Form", bound=BaseModel)


class FormError(Exception):
    """A message the screen can show as it is.

    `ours` is True when the failure was on our side, not the file's: no key, a refused key,
    OpenAI unreachable or busy, a timeout after retries, a server error. Such a file doesn't
    use up an upload slot (V9, decision 0009). A badly shaped reply is not ours.
    """

    def __init__(self, message: str, ours: bool = False):
        super().__init__(message)
        self.ours = ours


def fill_resume(text: str, client: Any = None) -> ResumeForm:
    return ask("fill_resume", wrap(text), ResumeForm, client)


def fill_job(text: str, client: Any = None) -> JobForm:
    return ask("fill_job", wrap(text), JobForm, client)


async def fill_resume_async(text: str, client: Any = None) -> ResumeForm:
    return await ask_async("fill_resume", wrap(text), ResumeForm, client)


async def fill_job_async(text: str, client: Any = None) -> JobForm:
    return await ask_async("fill_job", wrap(text), JobForm, client)


# Chat (V4): earlier messages, the new question, and the facts the app found.
CHAT_START, CHAT_END = "<<<CHAT_START>>>", "<<<CHAT_END>>>"
QUESTION_START, QUESTION_END = "<<<QUESTION_START>>>", "<<<QUESTION_END>>>"
FACTS_START, FACTS_END = "<<<FACTS_START>>>", "<<<FACTS_END>>>"
JOBS_START, JOBS_END = "<<<JOBS_START>>>", "<<<JOBS_END>>>"  # V9: job names for the sorter

# Every marker any prompt uses. All are removed from wrapped text before wrapping.
MARKERS: list[str] = [
    START,
    END,
    "<<<JOB_SKILLS_START>>>",
    "<<<JOB_SKILLS_END>>>",
    CHAT_START,
    CHAT_END,
    QUESTION_START,
    QUESTION_END,
    FACTS_START,
    FACTS_END,
    JOBS_START,
    JOBS_END,
]


def wrap(text: str, start: str = START, end: str = END) -> str:
    """Put uploaded text between markers. Copies of any marker inside it are removed,
    so a file can't end its data block early and slip in instructions."""
    for marker in MARKERS:
        text = text.replace(marker, "")
    return f"{start}\n{text}\n{end}"


BAD_SHAPE_ERRORS = (
    ValidationError,
    ValueError,
    openai.LengthFinishReasonError,
    openai.ContentFilterFinishReasonError,
)


def _plain(e: openai.OpenAIError) -> FormError:
    """An SDK error (after the SDK's own retries) as a message the screen can show."""
    if isinstance(e, openai.AuthenticationError):
        return FormError(BAD_KEY, ours=True)
    if isinstance(e, openai.RateLimitError):
        return FormError("OpenAI is busy or the account is out of credit. Try again.", ours=True)
    if isinstance(e, openai.APIConnectionError):  # includes timeouts
        return FormError("Couldn't reach OpenAI. Check the internet connection.", ours=True)
    return FormError("OpenAI returned an error. Try again in a moment.", ours=True)


def _request(
    prompt_name: str, data: str, form: type[BaseModel], model: str, effort: str | None
) -> dict[str, Any]:
    extra: dict[str, Any] = {"reasoning": {"effort": effort}} if effort else {}
    return {
        "model": model,
        "instructions": load(prompt_name),  # fixed text first, so prompt caching can work
        "input": data,
        "text_format": form,
        **extra,
    }


def ask(
    prompt_name: str,
    data: str,
    form: type[Form],
    client: Any = None,
    bad_shape: str = BAD_SHAPE,
    *,
    model: str | None = None,
    kind: llm.Kind = "upload",
    effort: str | None = None,
) -> Form:
    """One GPT call with structured output, checked by Pydantic. `data` is already wrapped.

    `model` defaults to the main model (config.MODEL). `kind` picks the retries and time limit
    of the shared client (core/llm.py). `effort` sets the reasoning effort, when given.
    The SDK retries network trouble; a bad reply is tried once more here (TRIES), then raises
    FormError(bad_shape).
    """
    model = model or config.MODEL
    if client is None:
        try:
            client = llm.client(kind)
        except llm.NoKey as e:
            raise FormError(NO_KEY, ours=True) from e
    request = _request(prompt_name, data, form, model, effort)
    with usage.track(prompt_name, model) as call:  # V12: one log line per call
        for _ in range(TRIES):
            call.attempt()
            try:
                reply = client.responses.parse(**request)
                call.add(reply)
            except BAD_SHAPE_ERRORS:
                continue  # bad shape → try again
            except openai.OpenAIError as e:
                raise _plain(e) from e
            parsed = getattr(reply, "output_parsed", None)
            if isinstance(parsed, form):
                return parsed
            # None means a refusal or an empty reply: also a bad shape.
        raise FormError(bad_shape)


async def ask_async(
    prompt_name: str,
    data: str,
    form: type[Form],
    client: Any = None,
    bad_shape: str = BAD_SHAPE,
    *,
    model: str | None = None,
    kind: llm.Kind = "upload",
    effort: str | None = None,
) -> Form:
    """`ask`, on the async client (V10: the upload runs its calls at the same time)."""
    model = model or config.MODEL
    if client is None:
        try:
            client = llm.async_client(kind)
        except llm.NoKey as e:
            raise FormError(NO_KEY, ours=True) from e
    request = _request(prompt_name, data, form, model, effort)
    with usage.track(prompt_name, model) as call:
        for _ in range(TRIES):
            call.attempt()
            try:
                reply = await client.responses.parse(**request)
                call.add(reply)
            except BAD_SHAPE_ERRORS:
                continue
            except openai.OpenAIError as e:
                raise _plain(e) from e
            parsed = getattr(reply, "output_parsed", None)
            if isinstance(parsed, form):
                return parsed
        raise FormError(bad_shape)
