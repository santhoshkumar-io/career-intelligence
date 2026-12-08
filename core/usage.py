"""Count GPT calls and tokens for one question, and work out what they cost.

`ask()` in core/forms.py reports every call here. A question is wrapped in `with meter():`,
so the sorter and answerer don't need to pass anything around.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any

from core import config


@dataclass
class Usage:
    calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0  # part of input_tokens, billed at the cached price
    output_tokens: int = 0

    def add(self, reply: Any) -> None:
        used = getattr(reply, "usage", None)
        if used is None:
            return
        self.input_tokens += getattr(used, "input_tokens", 0) or 0
        self.output_tokens += getattr(used, "output_tokens", 0) or 0
        details = getattr(used, "input_tokens_details", None)
        self.cached_tokens += getattr(details, "cached_tokens", 0) or 0

    def cost_usd(self, model: str | None = None) -> float | None:
        """None when the model's price isn't known (decision 0005): never a guess."""
        price = config.PRICES.get(model or config.MODEL)
        if price is None:
            return None
        per_input, per_cached, per_output = price
        fresh = self.input_tokens - self.cached_tokens
        total = (
            fresh * per_input + self.cached_tokens * per_cached + self.output_tokens * per_output
        )
        return round(total / 1_000_000, 6)


_current: ContextVar[Usage | None] = ContextVar("usage", default=None)


@contextmanager
def meter() -> Iterator[Usage]:
    u = Usage()
    token = _current.set(u)
    try:
        yield u
    finally:
        _current.reset(token)


def count_call() -> None:
    u = _current.get()
    if u is not None:
        u.calls += 1


def record(reply: Any) -> None:
    u = _current.get()
    if u is not None:
        u.add(reply)
