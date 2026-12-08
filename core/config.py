"""Settings, read from .env. The .env file wins over anything already set in the system."""

import os

from dotenv import load_dotenv

load_dotenv(override=True)

# Decision 0004. Pinned snapshot, so answers don't change when OpenAI updates the alias.
DEFAULT_MODEL = "gpt-5.4-mini-2026-03-17"
MODEL = os.getenv("OPENAI_MODEL") or DEFAULT_MODEL

# Decision 0005. USD per 1M tokens: (input, cached input, output), from OpenAI's model page,
# checked 2026-12-08. A model not listed here is logged with no cost rather than a guess.
PRICES: dict[str, tuple[float, float, float]] = {
    "gpt-5.4-mini-2026-03-17": (0.75, 0.075, 4.50),
    "gpt-5.4-mini": (0.75, 0.075, 4.50),
}

# Where the question log goes (V5). One JSON line per question.
LOG_DIR = os.getenv("LOG_DIR") or "logs"


def api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or None
