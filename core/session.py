"""One browser tab's session: a random id and the time of the last action (decision 0008).

Everything a tab owns (uploads, forms, matches, chat, its search pieces) hangs off the id.
After IDLE_SECONDS without an action, the next rerun clears it all. No login, nothing saved
between visits. No Streamlit here: the clock is passed in, so tests can move it.
"""

from dataclasses import dataclass, field
from uuid import uuid4

IDLE_SECONDS = 60 * 60  # 1 hour
EXPIRED = (
    "Your session was cleared after 1 hour without activity. Please upload your files again."
)


def new_id() -> str:
    return uuid4().hex


@dataclass
class Session:
    last_active: float
    id: str = field(default_factory=new_id)

    def expired(self, now: float) -> bool:
        return now - self.last_active > IDLE_SECONDS

    def touch(self, now: float) -> None:
        self.last_active = now
