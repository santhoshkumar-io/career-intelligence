"""The chat: sort the question → find the facts → answer from the facts only.

A fixed pipeline, not an agent loop (decision 0002). No web framework here.

V11 (decision 0013): `ask_stream` yields the answer text as it arrives; `ask` is the same
work without showing the text as it comes.
"""

from collections.abc import Generator, Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from core import answer as answer_step
from core import config, search, usage
from core.facts import REMOVED, find_facts, job_label, no_such_job, removed_note
from core.forms import (
    CHAT_END,
    CHAT_START,
    JOBS_END,
    JOBS_START,
    QUESTION_END,
    QUESTION_START,
    FormError,
    ask,
    wrap,
)
from core.log import log_action
from core.models import Answer, QuestionSort
from core.upload import Uploads

HISTORY = 6  # the last 6 chat messages go with each question
SORT_CHARS = 300  # each message the sorter sees is cut to this many characters
BAD_SORT = "Couldn't understand that question. Try asking it another way."
OFF_TOPIC = (
    "I can only help with your resume and these job posts: fit, skill gaps, experience "
    "and interview prep."
)


def job_lists(uploads: Uploads) -> str:
    """The job posts the sorter may name: current ones numbered in upload order, then removed."""
    lines = ["JOB POSTS (upload order):"]
    lines += [f"{i}. {job_label(j)}" for i, j in enumerate(uploads.jobs, 1)] or ["(none)"]
    if uploads.removed:
        lines.append("REMOVED JOB POSTS:")
        lines += [f"- {r.label}" for r in uploads.removed]
    return "\n".join(lines)


def sort_question(question: str, history: str, jobs: str, client: Any = None) -> QuestionSort:
    """One call to the small router model: what kind of question, and which job it names.

    Its input is kept small: the fixed instructions (sent as `instructions`), then the short
    history (the last HISTORY messages, each cut to SORT_CHARS), the job lists, and the
    question last. Job names are data from uploaded files, so they sit inside markers too.
    """
    data = "\n\n".join(
        [
            wrap(history or "(none)", CHAT_START, CHAT_END),
            wrap(jobs, JOBS_START, JOBS_END),
            wrap(question, QUESTION_START, QUESTION_END),
        ]
    )
    return ask(
        "sort",
        data,
        QuestionSort,
        client,
        bad_shape=BAD_SORT,
        model=config.ROUTER_MODEL,
        kind="chat",
        effort=config.ROUTER_EFFORT,
    )


def _names_in(question: str, labels: list[str]) -> list[str]:
    low = " ".join(question.split()).casefold()
    return [label for label in labels if " ".join(label.split()).casefold() in low]


@dataclass
class Message:
    role: Literal["user", "assistant"]
    text: str
    answer: Answer | None = None
    note: bool = False  # a note from the app ("X was removed."), not part of the history


@dataclass
class Chat:
    """The chat for this session. `sorter` and `answerer` are swapped for fakes in tests.

    `answerer(question, history, facts)` returns either a finished Answer or a stream
    (an iterable of text pieces with a `result` Answer at the end, as core/answer.py gives).
    """

    messages: list[Message] = field(default_factory=list)
    sorter: Any = sort_question
    answerer: Any = answer_step.stream_answer
    resume_id: str | None = None
    job_ids: list[str] = field(default_factory=list)  # the jobs the chat last saw

    def _last(self) -> list[Message]:
        return [m for m in self.messages if not m.note][-HISTORY:]

    def history(self, uploads: Uploads | None = None) -> str:
        """The last HISTORY messages. When jobs were removed, a line saying so comes first."""
        lines = [f"{m.role}: {m.text}" for m in self._last()]
        note = removed_note(uploads) if uploads else ""
        return "\n".join([note, *lines] if note else lines)

    def short_history(self, uploads: Uploads | None = None) -> str:
        """For the sorter: one line per message, each cut to SORT_CHARS characters."""
        lines = [f"{m.role}: {' '.join(m.text.split())[:SORT_CHARS]}" for m in self._last()]
        note = removed_note(uploads) if uploads else ""
        return "\n".join([note, *lines] if note else lines)

    def sync(self, uploads: Uploads) -> None:
        """Keep the chat in step with the files (V9):
        - a new or removed resume clears the chat: old answers were about another one;
        - an added job post keeps it;
        - a removed job post keeps it, with a note saying so."""
        current = uploads.resume.id if uploads.resume else None
        if self.resume_id is not None and current != self.resume_id:
            self.messages = []
        self.resume_id = current
        now = [j.id for j in uploads.jobs]
        gone = [i for i in self.job_ids if i not in now]
        for r in uploads.removed:
            if r.id in gone and self.messages:
                self.messages.append(Message("assistant", f"{r.label} was removed.", note=True))
        self.job_ids = now

    def _which_job(self, question: str, label: str | None, uploads: Uploads) -> Answer | str | None:
        """The job id the question is about, a fixed reply, or None (no job named)."""
        if label is None:
            return None
        job = uploads.job_by_label(label)
        if job is not None:
            return job.id
        gone = uploads.removed_by_label(label)
        if gone is not None:
            return Answer(answer=REMOVED.format(label=gone.label))
        return Answer(answer=no_such_job(label, len(uploads.jobs)))

    def reply(self, question: str, picked: str | None, uploads: Uploads, today: date) -> Answer:
        """Work out the answer. Never raises: errors come back as a plain reply.
        `picked` is the job id chosen in the picker, or None for "Compare all"."""
        steps = self._steps(question, picked, uploads, today)
        while True:
            try:
                next(steps)
            except StopIteration as done:
                return done.value

    def _steps(
        self, question: str, picked: str | None, uploads: Uploads, today: date
    ) -> Generator[str, None, Answer]:
        """Yield answer text as it streams; return the finished Answer."""
        # A question naming a removed job (and no current one) is answered by code, with no
        # model call at all.
        named_gone = _names_in(question, [r.label for r in uploads.removed])
        if named_gone and not _names_in(question, [j.label for j in uploads.jobs]):
            return Answer(answer=REMOVED.format(label=named_gone[-1]))

        # V11: an experience question searches the resume with the question itself, so its
        # embedding starts now, beside the sort (about 0.6 s saved; wasted on other types,
        # at a tiny cost).
        if uploads.resume and search.needs_search(uploads.resume.text):
            search.prefetch(question)
        try:
            sort = self.sorter(question, self.short_history(uploads), job_lists(uploads))
        except FormError as e:
            return Answer(answer=str(e), error=str(e))
        if sort.question_type == "off_topic":
            return Answer(answer=OFF_TOPIC, question_type="off_topic")

        # The job named in the question wins; otherwise the job picker decides.
        found = self._which_job(question, sort.job_label, uploads)
        if isinstance(found, Answer):
            found.question_type = sort.question_type
            return found
        job_id = found if found is not None else picked
        facts = find_facts(sort.question_type, job_id, uploads, today, question)
        if facts.message:
            return Answer(
                answer=facts.message,
                question_type=sort.question_type,
                job_id=facts.job_id,
                job_label=facts.job_label,
            )
        try:
            got = self.answerer(question, self.history(uploads), facts)
            if isinstance(got, Answer):
                return got
            yield from got  # a stream: the text as it arrives
            return got.result
        except FormError as e:
            return Answer(
                answer=str(e),
                question_type=sort.question_type,
                job_id=facts.job_id,
                job_label=facts.job_label,
                error=str(e),
            )

    def ask_stream(
        self,
        question: str,
        picked: str | None,
        uploads: Uploads,
        today: date,
        request_id: str | None = None,
    ) -> Iterator[str]:
        """Yield the answer text as it arrives. A fixed or non-streamed reply comes in one
        piece. When done, both messages are saved and one log line is written (V5).
        `request_id` is used for the log lines (V14: the API's X-Request-ID)."""
        question = question.strip()
        if not question:
            return
        streamed = False
        with usage.action("question", uploads.session_id, request_id) as used:
            steps = self._steps(question, picked, uploads, today)
            while True:
                try:
                    piece = next(steps)
                except StopIteration as done:
                    got: Answer = done.value
                    break
                streamed = True
                yield piece
            tags = [f"proof_lines_dropped={got.not_checked}"]
            if got.search_fallback:
                tags.append("search_fallback")
            used.run.tag(*tags)
            log_action(
                request_id=used.request_id,
                session_id=used.session_id,
                action="question",
                model_calls=used.calls,
                input_tokens=used.input_tokens,
                output_tokens=used.output_tokens,
                cost_usd=used.cost_usd(),
                seconds=usage.seconds_since(used),
                error=got.error,
                question_type=got.question_type,
                job_id=got.job_id[:12] if got.job_id else None,
                proof_lines_dropped=got.not_checked,
                search_fallback=got.search_fallback,
            )
        self.messages.append(Message("user", question))
        self.messages.append(Message("assistant", got.answer, got))
        if not streamed:
            yield got.answer

    def ask(self, question: str, picked: str | None, uploads: Uploads, today: date) -> None:
        """Answer, save both messages, and write one log line (V5)."""
        for _ in self.ask_stream(question, picked, uploads, today):
            pass
