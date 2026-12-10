"""Count model calls and tokens, work out what they cost, and log each call (V12).

A user action (an upload or a question) is wrapped in `with meter(action, session_id):`. It
gets a request id, which every call inside it carries, also across asyncio tasks and worker
threads started with a copied context. Each model call is wrapped in `with track(step, model)`:
one `call` line in the log, and a child run in LangSmith when tracing is on (core/trace.py).
"""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

from core import config, trace
from core.log import log_action, log_call


def tokens(reply: Any) -> tuple[int, int, int]:
    """(input, cached, output) tokens from a Responses reply or an embeddings reply."""
    used = getattr(reply, "usage", None)
    if used is None:
        return 0, 0, 0
    in_tokens = getattr(used, "input_tokens", None)
    if in_tokens is None:  # embeddings report prompt_tokens
        in_tokens = getattr(used, "prompt_tokens", 0)
    details = getattr(used, "input_tokens_details", None)
    cached = getattr(details, "cached_tokens", 0) or 0
    return in_tokens or 0, cached, getattr(used, "output_tokens", 0) or 0


@dataclass
class Usage:
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    session_id: str | None = None
    run: Any = None  # the action's LangSmith run (a trace.Span), when wrapped by action()
    started: float = field(default_factory=time.perf_counter)
    calls: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0  # part of input_tokens, billed at the cached price
    output_tokens: int = 0
    # Worked out call by call, at each call's own model's price (V8: two models per question).
    cost: float = 0.0
    priced: bool = True  # False once any call used a model with no known price

    def add(self, reply: Any, model: str | None = None) -> None:
        if getattr(reply, "usage", None) is None:
            return
        in_tokens, cached, out = tokens(reply)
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
def meter(session_id: str | None = None, request_id: str | None = None) -> Iterator[Usage]:
    """Count everything inside as one user action, with its own request id (or the one given:
    from V14 the API passes its X-Request-ID, so the reply header and the log lines match)."""
    u = Usage(session_id=session_id[:12] if session_id else None)
    if request_id:
        u.request_id = request_id
    token = _current.set(u)
    try:
        yield u
    finally:
        try:
            _current.reset(token)
        except ValueError:  # a stream closed from another context: nothing to undo there
            pass


@contextmanager
def action(
    name: str, session_id: str | None = None, request_id: str | None = None
) -> Iterator[Usage]:
    """One user action (`upload`, `match`, `question`): a meter, and the parent LangSmith run
    that its model calls hang under when tracing is on. The caller writes the `action` line."""
    with meter(session_id, request_id) as u:
        with trace.span(
            name, run_type="chain", request_id=u.request_id, session_id=u.session_id
        ) as run:
            u.run = run
            yield u


def refused(name: str, session_id: str | None = None, request_id: str | None = None) -> None:
    """A rate-limited action (V9): no model call, one `action` line, tagged in LangSmith."""
    with action(name, session_id, request_id) as u:
        u.run.tag("rate_limited")
        log_action(
            request_id=u.request_id,
            session_id=u.session_id,
            action=name,
            model_calls=0,
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            seconds=0.0,
            rate_limited=True,
        )


def seconds_since(u: Usage) -> float:
    return time.perf_counter() - u.started


def current() -> Usage | None:
    return _current.get()


def count_call() -> None:
    u = _current.get()
    if u is not None:
        u.calls += 1


def record(reply: Any, model: str | None = None) -> None:
    u = _current.get()
    if u is not None:
        u.add(reply, model)


@dataclass
class Call:
    """One model call being tracked: tries (bad-shape retries included) and its tokens."""

    step: str
    model: str
    tries: int = 0
    input_tokens: int = 0
    cached_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None

    def attempt(self) -> None:
        self.tries += 1
        count_call()

    def add(self, reply: Any) -> None:
        """Count a reply's tokens for this call and for the action around it."""
        i, c, o = tokens(reply)
        self.input_tokens += i
        self.cached_tokens += c
        self.output_tokens += o
        record(reply, self.model)

    def cost(self) -> float | None:
        got = call_cost(self.model, self.input_tokens, self.cached_tokens, self.output_tokens)
        return round(got, 8) if got is not None else None


def error_name(e: BaseException) -> str:
    """A fixed name for the log: the SDK error behind our plain message, never its text."""
    cause = e.__cause__ or e
    if type(e).__name__ == "FormError" and e.__cause__ is None:
        return "bad_shape"
    return type(cause).__name__


@contextmanager
def track(step: str, model: str) -> Iterator[Call]:
    """Wrap one model call: a `call` log line, and a LangSmith child run when tracing is on."""
    call = Call(step, model)
    u = _current.get()
    started = time.perf_counter()
    with trace.span(
        step,
        run_type="embedding" if step == "embed" else "llm",
        step=step,
        model=model,
        request_id=u.request_id if u else None,
        session_id=u.session_id if u else None,
    ) as run:
        try:
            yield call
        except BaseException as e:
            call.error = "stopped" if isinstance(e, GeneratorExit) else error_name(e)
            raise
        finally:
            run.meta(
                input_tokens=call.input_tokens,
                output_tokens=call.output_tokens,
                cached_tokens=call.cached_tokens,
                cost_usd=call.cost(),
                tries=call.tries,
            )
            log_call(
                request_id=u.request_id if u else None,
                session_id=u.session_id if u else None,
                step=step,
                model=model,
                input_tokens=call.input_tokens,
                cached_tokens=call.cached_tokens,
                output_tokens=call.output_tokens,
                cost_usd=call.cost(),
                seconds=time.perf_counter() - started,
                tries=call.tries,
                error=call.error,
            )
