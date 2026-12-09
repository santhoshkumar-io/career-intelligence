"""The app log (V12, decision 0012): JSON lines in logs/app.jsonl, and the same lines on the
console.

Two kinds of line:
- `call`: one per model call (a form, a match, an embedding, the sort, the answer).
- `action`: one summary per user action (an upload or a question).

The file is rotated: 5 files of 5 MB each. Only fixed fields are written: ids, numbers, step
and model names, and error type names. Never the question, the answer, file names, resume text,
phone numbers or emails (rule 6). Both functions take keyword arguments only, so free text
can't slip in under another name.
"""

import json
import logging
import threading
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

from core import config

FILE_NAME = "app.jsonl"
MAX_BYTES = 5 * 1024 * 1024
BACKUPS = 4  # app.jsonl plus 4 older files: 5 files of 5 MB at most

console = logging.getLogger("cia.app")
if not console.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    console.addHandler(_handler)
    console.setLevel(logging.INFO)
    console.propagate = False

_file = logging.getLogger("cia.app.file")
_file.setLevel(logging.INFO)
_file.propagate = False
_lock = threading.Lock()
_file_path: Path | None = None


def log_path() -> Path:
    return Path(config.LOG_DIR) / FILE_NAME


def _file_logger() -> logging.Logger:
    """The rotating file logger for the current LOG_DIR (tests move it per test)."""
    global _file_path
    path = log_path()
    with _lock:
        if _file_path != path:
            for old in list(_file.handlers):
                _file.removeHandler(old)
                old.close()
            path.parent.mkdir(parents=True, exist_ok=True)
            handler = RotatingFileHandler(
                path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8", delay=True
            )
            handler.setFormatter(logging.Formatter("%(message)s"))
            _file.addHandler(handler)
            _file_path = path
    return _file


def _write(line: dict) -> dict:
    text = json.dumps(line)
    console.info(text)
    try:
        _file_logger().info(text)
    except OSError:
        console.warning(json.dumps({"log_error": "couldn't write the log file"}))
    return line


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def log_call(
    *,
    request_id: str | None,
    session_id: str | None,
    step: str,
    model: str,
    input_tokens: int,
    cached_tokens: int,
    output_tokens: int,
    cost_usd: float | None,
    seconds: float,
    tries: int,
    error: str | None,
) -> dict:
    """One model call. `tries` counts bad-shape retries too; `error` is an error type name."""
    return _write(
        {
            "kind": "call",
            "time": _now(),
            "request_id": request_id,
            "session_id": session_id,
            "step": step,
            "model": model,
            "input_tokens": input_tokens,
            "cached_tokens": cached_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
            "seconds": round(seconds, 2),
            "tries": tries,
            "error": error,
        }
    )


def log_action(
    *,
    request_id: str | None,
    session_id: str | None,
    action: str,
    model_calls: int,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float | None,
    seconds: float,
    error: str | None = None,
    rate_limited: bool = False,
    # a question
    question_type: str | None = None,
    job_id: str | None = None,
    proof_lines_dropped: int | None = None,
    search_fallback: bool | None = None,
    # an upload
    files: int | None = None,
    kept: int | None = None,
    failed: int | None = None,
) -> dict:
    """One user action: `upload` or `question`. Costs include embeddings (V12)."""
    return _write(
        {
            "kind": "action",
            "time": _now(),
            "request_id": request_id,
            "session_id": session_id,
            "action": action,
            "model_calls": model_calls,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost_usd,
            "seconds": round(seconds, 2),
            "error": error,
            "rate_limited": rate_limited,
            "question_type": question_type,
            "job_id": job_id,  # the first 12 characters of the file hash, never the name
            "proof_lines_dropped": proof_lines_dropped,
            "search_fallback": search_fallback,
            "files": files,
            "kept": kept,
            "failed": failed,
        }
    )


def read_lines(kind: str | None = None) -> list[dict]:
    """The lines in the current log file (tests and the cost figures in the README)."""
    path = log_path()
    if not path.exists():
        return []
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [x for x in lines if kind is None or x.get("kind") == kind]
