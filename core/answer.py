"""Answer one chat question from the facts only. GPT writes the words; the lists, the table
and every number come from code (core/facts.py, core/score.py).

Proof lines are checked against the resume text before they are shown (V5).
"""

from typing import Any

from core import proof
from core.facts import Facts
from core.forms import CHAT_END, CHAT_START, QUESTION_END, QUESTION_START, ask, wrap
from core.models import Answer, AnswerReply

BAD_ANSWER = "Couldn't answer that. Try asking again."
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
    )
