"""One log line per chat question: JSON in logs/questions.jsonl, and the same line on the console.

Only fixed fields are written: numbers, the question type, and the app's own error messages.
Never the question, the answer, file names, resume text, phone numbers or emails (rule 6).
"""

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from core import config

FILE_NAME = "questions.jsonl"

console = logging.getLogger("cia.questions")
if not console.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    console.addHandler(_handler)
    console.setLevel(logging.INFO)
    console.propagate = False


def log_path() -> Path:
    return Path(config.LOG_DIR) / FILE_NAME


def log_question(
    *,
    question_type: str | None,
    job_id: str | None,
    gpt_calls: int,
    input_tokens: int,
    output_tokens: int,
    cost_usd: float | None,
    seconds: float,
    proof_lines_dropped: int,
    error: str | None,
) -> dict:
    """Write one line. Keyword-only, so no free text can slip in under another name."""
    line = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "question_type": question_type,
        "job_id": job_id,  # the first 12 characters of the file hash, never the name
        "gpt_calls": gpt_calls,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost_usd,
        "seconds": round(seconds, 2),
        "proof_lines_dropped": proof_lines_dropped,
        "error": error,
    }
    text = json.dumps(line)
    console.info(text)
    try:
        path = log_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        console.warning(json.dumps({"log_error": "couldn't write the log file"}))
    return line
