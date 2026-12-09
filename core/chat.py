"""The chat: sort the question → find the facts → answer from the facts only.

A fixed pipeline, not an agent loop (decision 0002). No Streamlit here.
"""

import time
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

from core import answer as answer_step
from core import config, usage
from core.facts import find_facts
from core.forms import CHAT_END, CHAT_START, QUESTION_END, QUESTION_START, FormError, ask, wrap
from core.log import log_question
from core.models import Answer, QuestionSort
from core.upload import Uploads

HISTORY = 6  # the last 6 chat messages go with each question
SORT_CHARS = 300  # each message the sorter sees is cut to this many characters
BAD_SORT = "Couldn't understand that question. Try asking it another way."
OFF_TOPIC = (
    "I can only help with your resume and these job posts: fit, skill gaps, experience "
    "and interview prep."
)


def sort_question(question: str, history: str, job_count: int, client: Any = None) -> QuestionSort:
    """One call to the small router model: what kind of question, and which job it names.

    Its input is kept small: the fixed instructions (sent as `instructions`), then the short
    history (the last HISTORY messages, each cut to SORT_CHARS), then the question last.
    """
    data = "\n\n".join(
        [
            wrap(history or "(none)", CHAT_START, CHAT_END),
            f"Number of job posts uploaded: {job_count}",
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


@dataclass
class Message:
    role: Literal["user", "assistant"]
    text: str
    answer: Answer | None = None


@dataclass
class Chat:
    """The chat for this session. `sorter` and `answerer` are swapped for fakes in tests."""

    messages: list[Message] = field(default_factory=list)
    sorter: Any = sort_question
    answerer: Any = answer_step.answer
    resume_id: str | None = None

    def history(self) -> str:
        last = self.messages[-HISTORY:]
        return "\n".join(f"{m.role}: {m.text}" for m in last)

    def short_history(self) -> str:
        """For the sorter: one line per message, each cut to SORT_CHARS characters."""
        last = self.messages[-HISTORY:]
        return "\n".join(f"{m.role}: {' '.join(m.text.split())[:SORT_CHARS]}" for m in last)

    def sync(self, uploads: Uploads) -> None:
        """A replaced or removed resume clears the chat: old answers were about another one."""
        current = uploads.resume.id if uploads.resume else None
        if self.resume_id is not None and current != self.resume_id:
            self.messages = []
        self.resume_id = current

    def reply(self, question: str, picked: int | None, uploads: Uploads, today: date) -> Answer:
        """Work out the answer. Never raises: errors come back as a plain reply."""
        history = self.history()
        try:
            sort = self.sorter(question, self.short_history(), len(uploads.jobs))
        except FormError as e:
            return Answer(answer=str(e), error=str(e))
        if sort.question_type == "off_topic":
            return Answer(answer=OFF_TOPIC, question_type="off_topic")

        # The job named in the question wins; otherwise the job picker decides.
        number = sort.job_number if sort.job_number is not None else picked
        facts = find_facts(sort.question_type, number, uploads, today, question)
        if facts.message:
            return Answer(
                answer=facts.message, question_type=sort.question_type, job_number=facts.job_number
            )
        try:
            return self.answerer(question, history, facts)
        except FormError as e:
            return Answer(
                answer=str(e),
                question_type=sort.question_type,
                job_number=facts.job_number,
                error=str(e),
            )

    def ask(self, question: str, picked: int | None, uploads: Uploads, today: date) -> None:
        """Answer, save both messages, and write one log line (V5)."""
        question = question.strip()
        if not question:
            return
        started = time.perf_counter()
        with usage.meter() as used:
            got = self.reply(question, picked, uploads, today)
        log_question(
            question_type=got.question_type,
            job_number=got.job_number,
            gpt_calls=used.calls,
            input_tokens=used.input_tokens,
            output_tokens=used.output_tokens,
            cost_usd=used.cost_usd(),
            seconds=time.perf_counter() - started,
            proof_lines_dropped=got.not_checked,
            error=got.error,
        )
        self.messages.append(Message("user", question))
        self.messages.append(Message("assistant", got.answer, got))
