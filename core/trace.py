"""Optional tracing in LangSmith (V12, decision 0012). The app works the same without it.

On only when LANGSMITH_API_KEY is set and LANGSMITH_TRACING is "true". Then each user action
(`upload`, `question`) is a parent run and each model call a child run, with ids, the step,
the model, token counts and tags as metadata.

What is never sent: resume text, job posts, questions, answers, file names. The runs are
created with empty inputs and outputs, and the LangSmith client also hides any inputs and
outputs (`hide_inputs` / `hide_outputs`), so nothing added later can leak either.

A tracing failure never breaks the app: it is swallowed and the work goes on.
"""

import os
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

_lock = threading.Lock()
_client: Any = None


def enabled() -> bool:
    return bool(os.getenv("LANGSMITH_API_KEY")) and (
        os.getenv("LANGSMITH_TRACING", "").strip().lower() == "true"
    )


def _hide(_: dict) -> dict:
    return {}


def client() -> Any:
    """The LangSmith client, built once, with inputs and outputs always hidden."""
    global _client
    with _lock:
        if _client is None:
            import langsmith

            _client = langsmith.Client(
                hide_inputs=_hide, hide_outputs=_hide, omit_traced_runtime_info=True
            )
        return _client


def use_client(c: Any) -> None:
    """Tests: send traces through this client (None: build the real one when needed)."""
    global _client
    with _lock:
        _client = c


class Span:
    """What a traced step can add to its run. Does nothing when tracing is off."""

    def __init__(self, run: Any = None):
        self.run = run

    def tag(self, *tags: str) -> None:
        if self.run is not None:
            try:
                self.run.add_tags(list(tags))
            except Exception:  # noqa: BLE001  (tracing never breaks the app)
                pass

    def meta(self, **values: Any) -> None:
        if self.run is not None:
            try:
                self.run.add_metadata(values)
            except Exception:  # noqa: BLE001
                pass


@contextmanager
def span(name: str, run_type: str = "chain", **metadata: Any) -> Iterator[Span]:
    """A run named `name` (a child of the current one, if any). Inputs and outputs: none."""
    if not enabled():
        yield Span()
        return
    manager = run = None
    try:
        import langsmith

        manager = langsmith.trace(
            name,
            run_type=run_type,
            inputs={},
            metadata=metadata,
            client=client(),
            project_name=os.getenv("LANGSMITH_PROJECT") or None,
        )
        run = manager.__enter__()
    except Exception:  # noqa: BLE001
        manager = run = None
    try:
        yield Span(run)
    except BaseException as e:
        _close(manager, type(e), e, e.__traceback__)
        raise
    else:
        _close(manager, None, None, None)


def _close(manager: Any, kind: Any, error: Any, tb: Any) -> None:
    if manager is None:
        return
    try:
        manager.__exit__(kind, error, tb)
    except Exception:  # noqa: BLE001
        pass
