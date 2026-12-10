"""The API on fake models, for browser checks and the end-to-end tests: no key, no cost.

    python -m tests.e2e_server [port]     (default 8010)

Scores come from code as usual; only the GPT steps are fakes (tests/fakes.py).
"""

import sys

import uvicorn

from api.main import create_app
from tests.fakes import FakeAnswerer, FakeFiller, FakeMatcher, FakeSorter


def no_embed(texts):
    raise RuntimeError("no embeddings on fake models")  # questions use the whole resume


def make_app():
    return create_app(
        filler=FakeFiller(),
        matcher=FakeMatcher(),
        embedder=no_embed,
        sorter=FakeSorter(),
        answerer=FakeAnswerer(),
        warm_up=False,
    )


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8010
    uvicorn.run(make_app(), host="127.0.0.1", port=port, workers=1)
