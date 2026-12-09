"""Answer one chat question from the facts only. GPT writes the words; the lists, the table
and every number come from code (core/facts.py, core/score.py).

Proof lines are checked against the resume text before they are shown (V5).

V11 (decision 0013): the answer streams. `stream_answer` yields the `answer` text as it grows
(core/stream.py); when the stream ends, the whole reply is checked by Pydantic and finished
exactly as before: proof lines checked, failed ones dropped, code-built lists added.
"""

from collections.abc import Iterator
from typing import Any

import openai

from core import config, llm, proof, usage
from core.facts import Facts
from core.forms import (
    BAD_SHAPE_ERRORS,
    CHAT_END,
    CHAT_START,
    NO_KEY,
    QUESTION_END,
    QUESTION_START,
    FormError,
    _plain,
    ask,
    load,
    wrap,
)
from core.models import Answer, AnswerReply
from core.stream import AnswerText

BAD_ANSWER = "Couldn't answer that, please ask again."
NOT_FOUND = "I don't see this in your resume."


def build_input(question: str, history: str, facts: Facts) -> str:
    """Earlier messages, the question and the facts, each in its own marked data block."""
    return "\n\n".join(
        [
            wrap(history or "(none)", CHAT_START, CHAT_END),
            wrap(question, QUESTION_START, QUESTION_END),
            facts.text,
        ]
    )


def answer(question: str, history: str, facts: Facts, client: Any = None) -> Answer:
    """One GPT call. Raises FormError with a plain message on failure."""
    data = build_input(question, history, facts)
    reply = ask("answer", data, AnswerReply, client, BAD_ANSWER, kind="chat")
    return finish(reply, facts)


class AnswerStream:
    """Iterate to get the answer text as it streams; then `result` holds the finished Answer.

    A badly shaped final reply is tried once more without streaming. If that fails too, or
    OpenAI can't be reached, `result` is a plain error reply (and `error` is set); the screen
    then shows the full message in place of any text streamed so far.
    """

    def __init__(self, question: str, history: str, facts: Facts, client: Any = None):
        self.data = build_input(question, history, facts)
        self.facts = facts
        self.client = client
        self.result: Answer | None = None

    def __iter__(self) -> Iterator[str]:
        try:
            reply = yield from self._stream()
            if reply is None:  # a badly shaped reply: once more, without streaming
                reply = ask("answer", self.data, AnswerReply, self.client, BAD_ANSWER, kind="chat")
            self.result = finish(reply, self.facts)
        except FormError as e:
            self.result = self._error(str(e))

    def _error(self, message: str) -> Answer:
        return Answer(
            answer=message,
            question_type=self.facts.question_type,
            job_id=self.facts.job_id,
            job_label=self.facts.job_label,
            error=message,
            search_fallback=self.facts.search_fallback,
        )

    def _stream(self) -> Iterator[str]:
        """Yield the growing answer text; return the parsed reply, or None if badly shaped."""
        client = self.client
        if client is None:
            try:
                client = llm.client("chat")
            except llm.NoKey as e:
                raise FormError(NO_KEY, ours=True) from e
        text = AnswerText()
        with usage.track("answer", config.MODEL) as call:  # V12: one log line per call
            call.attempt()
            try:
                with client.responses.stream(
                    model=config.MODEL,
                    instructions=load("answer"),
                    input=self.data,
                    text_format=AnswerReply,
                ) as stream:
                    for event in stream:
                        if getattr(event, "type", "") == "response.output_text.delta":
                            new = text.feed(event.delta)
                            if new:
                                yield new
                    final = stream.get_final_response()
            except BAD_SHAPE_ERRORS:
                call.error = "bad_shape"
                return None
            except openai.OpenAIError as e:
                raise _plain(e) from e
            call.add(final)
        parsed = getattr(final, "output_parsed", None)
        return parsed if isinstance(parsed, AnswerReply) else None


def stream_answer(question: str, history: str, facts: Facts, client: Any = None) -> AnswerStream:
    """The streamed answer (V11). Never raises: errors end up in `.result`."""
    return AnswerStream(question, history, facts, client)


def finish(reply: AnswerReply, facts: Facts) -> Answer:
    """Put GPT's reply together with what the code built.

    Every proof line is checked against the resume text (core/proof.py). A line that isn't
    there, or proves nothing, is dropped and counted in `not_checked`.
    """
    kept: list[str] = []
    dropped = 0
    # Only an experience question ("Do I know Rust?") gets the fixed reply. For interview
    # prep or gaps, a skill they lack is expected, and GPT's advice is the answer.
    if reply.not_found and facts.question_type == "experience":
        text = NOT_FOUND  # experience questions always have a resume (core/facts.py)
    else:
        text = reply.answer.strip()
        for line in (p.strip() for p in reply.proof_lines):
            if not line:
                continue
            if proof.check(line, facts.resume_text):
                kept.append(line)
            else:
                dropped += 1
    return Answer(
        answer=text,
        question_type=facts.question_type,
        proof_lines=kept,
        not_found=reply.not_found and facts.question_type == "experience",
        missing=facts.missing,
        partly=facts.partly,
        table=facts.table,
        not_checked=dropped,
        job_id=facts.job_id,
        job_label=facts.job_label,
        search_fallback=facts.search_fallback,
    )
