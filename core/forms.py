"""Fill a fixed form from a file's text with GPT (structured output, checked by Pydantic).

A bad reply is tried once more, then becomes a FormError with a plain message.
Nothing here logs file text (rule 6).
"""

from typing import Any, TypeVar

import openai
from pydantic import BaseModel, ValidationError

from core import config
from core.models import JobForm, ResumeForm
from core.prompts import load

START = "<<<DOCUMENT_START>>>"
END = "<<<DOCUMENT_END>>>"
TRIES = 2  # the first try plus 1 retry (plan: "1 retry on a broken form")

BAD_SHAPE = "Couldn't fill in the details for this file. Try uploading it again."
NO_KEY = "No OpenAI API key. Add OPENAI_API_KEY to .env."

Form = TypeVar("Form", bound=BaseModel)


class FormError(Exception):
    """A message the screen can show as it is."""


def fill_resume(text: str, client: Any = None) -> ResumeForm:
    return _fill("fill_resume", text, ResumeForm, client)


def fill_job(text: str, client: Any = None) -> JobForm:
    return _fill("fill_job", text, JobForm, client)


def wrap(text: str) -> str:
    """Put the file text between the markers. Copies of the markers inside it are removed,
    so a file can't end the data block early and slip in instructions."""
    for marker in (START, END):
        text = text.replace(marker, "")
    return f"{START}\n{text}\n{END}"


def _fill(prompt_name: str, text: str, form: type[Form], client: Any) -> Form:
    if client is None:
        if not config.api_key():
            raise FormError(NO_KEY)
        client = openai.OpenAI(api_key=config.api_key())

    instructions = load(prompt_name)
    data = wrap(text)
    for _ in range(TRIES):
        try:
            reply = client.responses.parse(
                model=config.MODEL,
                instructions=instructions,
                input=data,
                text_format=form,
            )
        except (
            ValidationError,
            ValueError,
            openai.LengthFinishReasonError,
            openai.ContentFilterFinishReasonError,
        ):
            continue  # bad shape → try again
        except openai.AuthenticationError as e:
            raise FormError("OpenAI refused the API key. Check OPENAI_API_KEY in .env.") from e
        except openai.RateLimitError as e:
            raise FormError("OpenAI is busy or the account is out of credit. Try again.") from e
        except (openai.APIConnectionError, openai.APITimeoutError) as e:
            raise FormError("Couldn't reach OpenAI. Check the internet connection.") from e
        except openai.APIError as e:
            raise FormError("OpenAI returned an error. Try again in a moment.") from e

        parsed = getattr(reply, "output_parsed", None)
        if isinstance(parsed, form):
            return parsed
        # None means a refusal or an empty reply: also a bad shape.
    raise FormError(BAD_SHAPE)
