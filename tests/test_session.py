"""V9: one session per browser tab, cleared after 1 hour without activity (decision 0008)."""

from core.session import IDLE_SECONDS, Session
from core.upload import Uploads


def test_a_session_expires_after_an_hour_idle():
    s = Session(last_active=1000.0)
    assert not s.expired(1000.0 + IDLE_SECONDS)  # exactly an hour: still fine
    assert s.expired(1000.0 + 61 * 60)
    s.touch(1000.0 + 59 * 60)
    assert not s.expired(1000.0 + 61 * 60)


def test_each_session_gets_its_own_random_id():
    ids = {Session(last_active=0).id for _ in range(50)}
    assert len(ids) == 50 and all(len(i) == 32 for i in ids)
    assert Uploads().session_id != Uploads().session_id
