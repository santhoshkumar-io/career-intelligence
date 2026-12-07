"""Settings, read from .env. The .env file wins over anything already set in the system."""

import os

from dotenv import load_dotenv

load_dotenv(override=True)

# Decision 0004. Pinned snapshot, so answers don't change when OpenAI updates the alias.
DEFAULT_MODEL = "gpt-5.4-mini-2026-03-17"
MODEL = os.getenv("OPENAI_MODEL") or DEFAULT_MODEL


def api_key() -> str | None:
    return os.getenv("OPENAI_API_KEY") or None
