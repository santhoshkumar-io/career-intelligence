"""Rate limits per network address: a sliding window kept in memory (decision 0009).

- 100 chat questions per hour per address.
- 30 file uploads per hour per address. Every file offered counts, including ones the app
  rejects; a file that failed on our side (OpenAI unreachable, a timeout after retries, a server
  error) gets its slot back.

In memory: the limits reset when the app restarts, and several app copies don't share them.
Thread-safe, because the API runs requests in worker threads. No web framework here.
"""

import math
import threading
import time
from collections import deque
from collections.abc import Callable

WINDOW_SECONDS = 60 * 60
QUESTIONS_PER_HOUR = 100
UPLOADS_PER_HOUR = 30
LOCAL = "local"  # the key when the address is unknown (running on localhost)


class Limiter:
    """At most `limit` uses per `window` seconds for each key."""

    def __init__(
        self, limit: int, window: float = WINDOW_SECONDS, clock: Callable[[], float] = time.time
    ):
        self.limit = limit
        self.window = window
        self.clock = clock
        self._uses: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _live(self, key: str, now: float) -> deque[float]:
        uses = self._uses.setdefault(key, deque())
        while uses and uses[0] <= now - self.window:
            uses.popleft()
        return uses

    def take(self, key: str, n: int = 1) -> float | None:
        """Use n slots. Returns None if allowed, or the seconds to wait before n slots are free
        (nothing is used then: the whole batch is refused)."""
        with self._lock:
            now = self.clock()
            uses = self._live(key, now)
            over = len(uses) + n - self.limit
            if over <= 0:
                uses.extend([now] * n)
                return None
            if n > self.limit:
                return self.window  # can never fit; say "an hour"
            return max(0.0, uses[over - 1] + self.window - now)

    def refund(self, key: str, n: int = 1) -> None:
        """Give back n slots (the newest ones)."""
        with self._lock:
            uses = self._uses.get(key)
            for _ in range(min(n, len(uses or ()))):
                uses.pop()

    def used(self, key: str) -> int:
        with self._lock:
            return len(self._live(key, self.clock()))


questions = Limiter(QUESTIONS_PER_HOUR)
uploads = Limiter(UPLOADS_PER_HOUR)


def key_for(ip: object) -> str:
    """The address as a key; anything that isn't a real address (None on localhost) → "local"."""
    return ip if isinstance(ip, str) and ip else LOCAL


def wait_text(seconds: float) -> str:
    minutes = max(1, math.ceil(seconds / 60))
    return "1 minute" if minutes == 1 else f"{minutes} minutes"


def questions_refused(seconds: float) -> str:
    return (
        f"You've reached {QUESTIONS_PER_HOUR} questions this hour. "
        f"Try again in {wait_text(seconds)}."
    )


def uploads_refused(seconds: float) -> str:
    return (
        f"You've reached {UPLOADS_PER_HOUR} file uploads this hour. "
        f"Try again in {wait_text(seconds)}."
    )
