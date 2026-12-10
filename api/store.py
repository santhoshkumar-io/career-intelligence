"""Sessions in memory (replaces Streamlit's session_state; decision 0015).

Each session holds what one browser tab owns: the core Session (id and last action), its
Uploads, its Chat, and a lock so only one change runs at a time.

In memory means: one API worker process only, and everything is gone on restart. Several API
copies would need a shared store such as Redis (see the README's production plan).
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from core import search
from core.chat import Chat
from core.session import IDLE_SECONDS, Session
from core.upload import Uploads


@dataclass
class Entry:
    session: Session
    uploads: Uploads
    chat: Chat
    lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def id(self) -> str:
        return self.session.id


class SessionStore:
    """Thread-safe: FastAPI runs plain `def` routes in a thread pool."""

    def __init__(
        self,
        make_uploads: Callable[[], Uploads] = Uploads,
        make_chat: Callable[[], Chat] = Chat,
        clock: Callable[[], float] = time.time,
    ):
        self.make_uploads = make_uploads
        self.make_chat = make_chat
        self.clock = clock
        self._entries: dict[str, Entry] = {}
        self._lock = threading.Lock()

    def create(self) -> Entry:
        uploads = self.make_uploads()  # first, so the session reuses its id (as v1 did)
        now = self.clock()
        entry = Entry(Session(last_active=now, id=uploads.session_id), uploads, self.make_chat())
        with self._lock:
            self._entries[entry.id] = entry
        search.touch(entry.id, now)
        return entry

    def get(self, session_id: str | None) -> Entry | None:
        """The live session, touched; None if unknown or expired (an expired one is cleared)."""
        if not session_id:
            return None
        now = self.clock()
        with self._lock:
            entry = self._entries.get(session_id)
            if entry is None:
                return None
            if entry.session.expired(now):
                del self._entries[session_id]
                entry = None
            else:
                entry.session.touch(now)
        if entry is None:
            search.drop_session(session_id)
            return None
        search.touch(session_id, now)
        return entry

    def expires_in(self, entry: Entry) -> int:
        return max(0, int(IDLE_SECONDS - (self.clock() - entry.session.last_active)))

    def drop(self, session_id: str) -> None:
        with self._lock:
            self._entries.pop(session_id, None)
        search.drop_session(session_id)

    def sweep(self) -> int:
        """Clear every expired session that isn't busy. Returns how many were cleared."""
        now = self.clock()
        with self._lock:
            gone = [
                sid
                for sid, e in self._entries.items()
                if e.session.expired(now) and not e.lock.locked()
            ]
            for sid in gone:
                del self._entries[sid]
        for sid in gone:
            search.drop_session(sid)
        return len(gone)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)
