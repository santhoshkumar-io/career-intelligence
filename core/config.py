"""Settings, read from the environment and .env.

Real environment variables win over .env (decision 0007): a stale key set in the system must be
removed there, not hidden by .env.
"""

import os

from dotenv import load_dotenv

load_dotenv(override=False)

# Decision 0007. Every model is set here, once, and each can be overridden from the environment.
# Main model: resume form, job form, matching, chat answer. Pinned snapshot, so answers don't
# change when OpenAI moves the alias.
DEFAULT_MODEL = "gpt-5.4-mini-2026-03-17"
MODEL = os.getenv("OPENAI_MODEL") or DEFAULT_MODEL

# Sorter (router): picks the question type and the job. OpenAI publishes no dated snapshot for
# gpt-6-luna, so the alias is used. It reasons by default; "none" keeps it fast.
DEFAULT_ROUTER_MODEL = "gpt-6-luna"
ROUTER_MODEL = os.getenv("OPENAI_ROUTER_MODEL") or DEFAULT_ROUTER_MODEL
ROUTER_EFFORT = "none"

# Search (embeddings), decision 0001.
DEFAULT_EMBED_MODEL = "text-embedding-3-small"
EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL") or DEFAULT_EMBED_MODEL

# Every call: a time limit in seconds, and the SDK's own retries (it backs off, and retries only
# connection errors, timeouts, 408, 409, 429 and 5xx; never a refused key).
TIMEOUT = 30.0
RETRIES = {"upload": 2, "chat": 1}  # upload: forms, match, embeddings; chat: sorter, answer

# Decisions 0005 and 0007. USD per 1M tokens: (input, cached input, output), standard tier, from
# developers.openai.com/api/docs/pricing, checked 2026-12-09. A model not listed here is logged
# with no cost rather than a guess.
PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-5.4-mini-2026-03-17": (0.75, 0.075, 4.50),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
    "gpt-6-luna": (0.10, 0.01, 0.50),
    "text-embedding-3-small": (0.02, 0.02, 0.0),
}

# Where the log goes (V5). One JSON line per question.
LOG_DIR = os.getenv("LOG_DIR") or "logs"


def api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or None
