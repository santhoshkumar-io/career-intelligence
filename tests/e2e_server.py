"""The API on fake models, for browser checks and the end-to-end tests: no key, no cost.

    python -m tests.e2e_server [port] [--slow SECONDS]     (default port 8010)

Scores come from code as usual; only the GPT steps are fakes (tests/fakes.py).
`--slow S` makes the Nth job match take N * S seconds, like real GPT calls finishing at
different times, so score cards visibly arrive one after another.
`--fail-matches N` makes the first N matches fail, to try Retry.
A file containing DISAGREE makes the fake GPT call it a job post, to try "Is this your resume?".
Chat answers stream word by word (`--word-delay`, default 0.05 s). The question's words pick
its type, as GPT would: "gap"/"missing" → skill gaps, "compare"/"best" → compare jobs,
"interview" → interview prep, "weather"/"recipe" → off topic, anything else → experience.
"fail" in a question makes the answer fail, to try the error path.

Test-only route (never in api/): POST /api/v1/e2e/limits {"uploads": N, "questions": M} sets
the hourly limits and clears what was used, so each Playwright run starts fresh and the
rate-limit run can hit a limit quickly.
"""

import argparse
import asyncio
import time

import uvicorn
from fastapi import Body, FastAPI

from api.main import create_app
from core import limits
from core.answer import BAD_ANSWER, finish
from core.forms import FormError
from core.models import AnswerReply
from tests.fakes import FakeFiller, FakeMatcher, FakeSorter

DISAGREE = "[e2e: gpt says job post]"


def no_embed(texts):
    raise RuntimeError("no embeddings on fake models")  # questions use the whole resume


class SlowMatcher(FakeMatcher):
    """Async, like the real matcher (the pipeline prefers `match_job_async`), so matches
    run at the same time and the Nth of an upload finishes after N * slow seconds. The Nth
    also says "no" to its first N - 1 skills, so the cards' scores differ."""

    def __init__(self, slow: float, fail: int = 0):
        super().__init__(fail=fail)
        self.slow = slow
        self.started = 0

    async def match_job_async(self, resume_text, job_form):
        self.started += 1
        n = self.started % 5 or 5
        await asyncio.sleep(n * self.slow)
        found = self.match_job(resume_text, job_form)
        return [
            m.model_copy(update={"verdict": "no", "proof": None}) if i < n - 1 else m
            for i, m in enumerate(found)
        ]


SORTS = {
    "gap": ("skill_gaps", None),
    "missing": ("skill_gaps", None),
    "compare": ("compare_jobs", None),
    "best": ("compare_jobs", None),
    "interview": ("interview_prep", None),
    "weather": ("off_topic", None),
    "recipe": ("off_topic", None),
}

# The answer's words differ by question type, like GPT's would. The first proof line is in
# samples/sample_resume.pdf; the second isn't, so the proof check drops it and the screen
# shows "1 proof line removed".
TEXTS = {
    "experience": (
        "From your resume, you have **hands-on backend experience**: you built REST APIs in "
        "Python with FastAPI and shipped services with Docker on AWS.\n\n"
        "- Strongest match: Python and FastAPI\n- Worth adding: more on testing at scale"
    ),
    "skill_gaps": (
        "You're close on this one. The gaps are listed below; your **FastAPI and Docker** "
        "work carries over to the rest."
    ),
    "interview_prep": (
        "Be ready to walk through:\n\n- the REST APIs you built with FastAPI\n"
        "- how you shipped them with Docker on AWS\n- one testing story, start to end"
    ),
    "compare_jobs": "Going by the scores below, the **first job** fits you best.",
}
PROOF = [
    "Built REST APIs in Python with FastAPI, used by 40 partner banks.",
    "Led a team of 40 engineers at NASA.",
]


def reply_for(question_type: str) -> AnswerReply:
    return AnswerReply(
        answer=TEXTS.get(question_type, TEXTS["experience"]), proof_lines=PROOF, not_found=False
    )


class Streamed:
    """Like core.answer.AnswerStream: iterate for the text, then `result`."""

    def __init__(self, facts, delay: float):
        self.facts, self.delay = facts, delay
        self.result = None

    def __iter__(self):
        reply = reply_for(self.facts.question_type)
        words = reply.answer.split(" ")
        for i, word in enumerate(words):
            time.sleep(self.delay)
            yield word if i == len(words) - 1 else word + " "
        self.result = finish(reply, self.facts)


class StreamingAnswerer:
    def __init__(self, delay: float):
        self.delay = delay

    def __call__(self, question, history, facts):
        if "fail" in question.lower():
            raise FormError(BAD_ANSWER)
        return Streamed(facts, self.delay)


def add_test_routes(app: FastAPI) -> None:
    @app.post("/api/v1/e2e/limits", include_in_schema=False)
    def set_limits(
        uploads: int = Body(limits.UPLOADS_PER_HOUR),
        questions: int = Body(limits.QUESTIONS_PER_HOUR),
    ) -> dict[str, int]:
        for limiter, n in ((limits.uploads, uploads), (limits.questions, questions)):
            limiter.limit = n
            limiter._uses.clear()
        return {"uploads": uploads, "questions": questions}


def make_app(slow: float = 0.0, fail_matches: int = 0, word_delay: float = 0.05):
    app = create_app(
        filler=FakeFiller(says={DISAGREE: "job_post"}),
        matcher=SlowMatcher(slow, fail_matches),
        embedder=no_embed,
        sorter=FakeSorter(says=SORTS),
        answerer=StreamingAnswerer(word_delay),
        warm_up=False,
    )
    add_test_routes(app)
    return app


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", type=int, default=8010)
    ap.add_argument("--slow", type=float, default=0.0)
    ap.add_argument("--fail-matches", type=int, default=0)
    ap.add_argument("--word-delay", type=float, default=0.05)
    args = ap.parse_args()
    app = make_app(args.slow, args.fail_matches, args.word_delay)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)
