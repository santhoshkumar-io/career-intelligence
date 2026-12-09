"""V9: one session per browser tab, cleared after 1 hour without activity (decision 0008)."""

from core import search
from core.session import EXPIRED, IDLE_SECONDS, Session
from core.upload import Uploads
from tests.test_app import RESUME, TXT, ask, jd, jobs_box, markdown, resume_box, start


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


def test_two_tabs_never_see_each_others_files_or_chat():
    tab1, tab2 = start(), start()
    resume_box(tab1).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(tab1).set_value([jd(1)]).run()
    ask(tab1, "Do I know SQL?")
    tab2.run()
    s1, s2 = tab1.session_state, tab2.session_state
    assert s1["session"].id != s2["session"].id
    assert s1["uploads"].session_id == s1["session"].id  # the tab's files hang off its id
    assert s1["uploads"].resume and s1["uploads"].jobs and s1["chat"].messages
    assert s2["uploads"].resume is None and s2["uploads"].jobs == []
    assert s2["chat"].messages == []
    assert not tab2.chat_input  # nothing uploaded in tab 2: chat is off


def test_an_hour_idle_clears_the_tab_on_the_next_rerun(monkeypatch):
    dropped = []
    monkeypatch.setattr(search, "drop_session", dropped.append)
    at = start()
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    ask(at, "Do I know SQL?")
    old = at.session_state["session"]
    assert at.session_state["uploads"].resume is not None

    old.last_active -= 61 * 60  # the clock moved 61 minutes on since the last action
    at.run()

    assert EXPIRED in [w.value for w in at.warning]
    assert at.session_state["uploads"].resume is None
    assert at.session_state["chat"].messages == []
    assert dropped == [old.id]  # its search pieces too
    assert at.session_state["session"].id != old.id  # a fresh session
    assert "Here is what I found." not in markdown(at)


def test_a_rerun_within_the_hour_keeps_everything():
    at = start()
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    at.session_state["session"].last_active -= 59 * 60
    at.run()
    assert at.session_state["uploads"].resume is not None
    assert EXPIRED not in [w.value for w in at.warning]
