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
    # Worked out call by call, at each call's own model's price (V8: two models per question).
    cost: float = 0.0
    priced: bool = True  # False once any call used a model with no known price

    def add(self, reply: Any, model: str | None = None) -> None:
        used = getattr(reply, "usage", None)
        if used is None:
            return
        in_tokens = getattr(used, "input_tokens", 0) or 0
        out = getattr(used, "output_tokens", 0) or 0
        details = getattr(used, "input_tokens_details", None)
        cached = getattr(details, "cached_tokens", 0) or 0
        self.input_tokens += in_tokens
        self.output_tokens += out
        self.cached_tokens += cached
        call = call_cost(model or config.MODEL, in_tokens, cached, out)
        if call is None:
            self.priced = False
        else:
            self.cost += call

    def cost_usd(self) -> float | None:
        """None when any call's model price isn't known (decision 0005): never a guess."""
        return round(self.cost, 6) if self.priced else None


def call_cost(
    model: str, input_tokens: int, cached_tokens: int, output_tokens: int
) -> float | None:
    """USD for one call, or None if the model's price isn't in config.PRICES."""
    price = config.PRICES.get(model)
    if price is None:
        return None
    per_input, per_cached, per_output = price
    fresh = input_tokens - cached_tokens
    return (fresh * per_input + cached_tokens * per_cached + output_tokens * per_output) / 1e6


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


def record(reply: Any, model: str | None = None) -> None:
    u = _current.get()
    if u is not None:
        u.add(reply, model)
