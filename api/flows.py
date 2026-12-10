"""Steps the v1 screen ran on every rerun, done once after each change instead (V15)."""

from datetime import date

from api import mapping
from api import schemas as s
from api.store import Entry
from core import limits


def settle(entry: Entry, request_id: str | None) -> None:
    """After any change: match pairs left unmatched (a confirmed file, a replaced resume, a
    retried match), then keep the chat in step with the files (it clears on a new resume and
    notes a removed job)."""
    up = entry.uploads
    if up.resume and up.jobs and up.to_match():
        up.run_matches(request_id=request_id)
    entry.chat.sync(up)


def state(entry: Entry, ip: str, today: date) -> s.AppState:
    return mapping.state(entry.uploads, ip, today)


def give_back_failed_slots(entry: Entry, ip: str) -> None:
    """A file that failed on our side (OpenAI down, timeout, server error) doesn't count."""
    up = entry.uploads
    if up.our_failures:
        limits.uploads.refund(ip, up.our_failures)
        up.our_failures = 0
