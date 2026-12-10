"""One browser tab's session: a random id and the time of the last action (decision 0008).

Everything a tab owns (uploads, forms, matches, chat, its search pieces) hangs off the id.
After IDLE_SECONDS without an action, the next rerun clears it all. No login, nothing saved
between visits. No web framework here: the clock is passed in, so tests can move it.
"""

import secrets
from dataclasses import dataclass, field

IDLE_SECONDS = 60 * 60  # 1 hour
EXPIRED = (
    "Your session was cleared after 1 hour without activity. Please upload your files again."
)


def new_id() -> str:
    """A random 128-bit id, as 32 hex characters (V14: it travels in a header)."""
    return secrets.token_hex(16)


@dataclass
class Session:
    last_active: float
    id: str = field(default_factory=new_id)

    def expired(self, now: float) -> bool:
        return now - self.last_active > IDLE_SECONDS

    def touch(self, now: float) -> None:
        self.last_active = now
