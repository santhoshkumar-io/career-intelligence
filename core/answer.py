"""Answer one chat question from the facts only. GPT writes the words; the lists, the table
and every number come from code (core/facts.py, core/score.py).

Checking proof lines against the resume text is V5.
"""

from typing import Any

from core.facts import Facts
from core.forms import CHAT_END, CHAT_START, QUESTION_END, QUESTION_START, ask, wrap
from core.models import Answer, AnswerReply

BAD_ANSWER = "Couldn't answer that. Try asking again."
NOT_FOUND = "I don't see this in your resume."
NOT_FOUND_NO_RESUME = "I don't see this in your files."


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
    reply = ask("answer", build_input(question, history, facts), AnswerReply, client, BAD_ANSWER)
    return finish(reply, facts)


def finish(reply: AnswerReply, facts: Facts) -> Answer:
    """Put GPT's reply together with what the code built."""
    if reply.not_found:
        text = NOT_FOUND if facts.has_resume else NOT_FOUND_NO_RESUME
        proof: list[str] = []
    else:
        text = reply.answer.strip()
        proof = [p.strip() for p in reply.proof_lines if p.strip()]
    return Answer(
        answer=text,
        question_type=facts.question_type,
        proof_lines=proof,
        not_found=reply.not_found,
        missing=facts.missing,
        partly=facts.partly,
        table=facts.table,
    )
