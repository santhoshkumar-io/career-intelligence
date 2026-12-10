"""The API on fake models, for browser checks and the end-to-end tests: no key, no cost.

    python -m tests.e2e_server [port] [--slow SECONDS]     (default port 8010)

Scores come from code as usual; only the GPT steps are fakes (tests/fakes.py).
`--slow S` makes the Nth job match take N * S seconds, like real GPT calls finishing at
different times, so score cards visibly arrive one after another.
`--fail-matches N` makes the first N matches fail, to try Retry.
A file containing DISAGREE makes the fake GPT call it a job post, to try "Is this your resume?".
"""

import argparse
import asyncio

import uvicorn

from api.main import create_app
from tests.fakes import FakeAnswerer, FakeFiller, FakeMatcher, FakeSorter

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


def make_app(slow: float = 0.0, fail_matches: int = 0):
    return create_app(
        filler=FakeFiller(says={DISAGREE: "job_post"}),
        matcher=SlowMatcher(slow, fail_matches),
        embedder=no_embed,
        sorter=FakeSorter(),
        answerer=FakeAnswerer(),
        warm_up=False,
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", type=int, default=8010)
    ap.add_argument("--slow", type=float, default=0.0)
    ap.add_argument("--fail-matches", type=int, default=0)
    args = ap.parse_args()
    app = make_app(args.slow, args.fail_matches)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1)
