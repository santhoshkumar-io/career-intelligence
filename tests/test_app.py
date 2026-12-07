"""Drive the real screen (app.py) with Streamlit's test runner: upload files, read what shows."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tests.pdf_maker import make_pdf, make_scanned_pdf
from tests.test_doc_type import JOB_POST, RESUME

APP = str(Path(__file__).parent.parent / "app.py")
TXT = "text/plain"


@pytest.fixture
def at() -> AppTest:
    return AppTest.from_file(APP, default_timeout=30).run()


def resume_box(at: AppTest):
    return next(u for u in at.get("file_uploader") if u.key.startswith("resume_"))


def jobs_box(at: AppTest):
    return next(u for u in at.get("file_uploader") if u.key.startswith("jobs_"))


def shown(at: AppTest) -> str:
    """All the messages and expander labels on the screen, as one string."""
    parts = [e.value for e in (*at.error, *at.warning)]
    parts += [e.label for e in at.expander]
    return "\n".join(parts)


def jd(n: int) -> tuple[str, bytes, str]:
    return (f"job{n}.txt", f"Job {n}. {JOB_POST}".encode(), TXT)


def test_screen_loads(at):
    assert not at.exception
    assert at.title[0].value == "Career Intelligence Assistant"


def test_resume_text_is_shown(at):
    resume_box(at).upload("cv.pdf", make_pdf(RESUME.splitlines()[:6])).run()
    assert "cv.pdf:" in shown(at) and "words read" in shown(at)


def test_six_job_posts_blocked_and_nothing_read(at):
    jobs_box(at).set_value([jd(i) for i in range(6)]).run()
    assert "Up to 5 job posts. You added 6. Remove 1 to continue." in shown(at)
    assert not at.expander  # nothing was read


def test_scanned_pdf_cant_be_read(at):
    resume_box(at).upload("scan.pdf", make_scanned_pdf()).run()
    assert "scan.pdf: Can't read this file" in shown(at)
    assert not at.exception


def test_resume_in_job_box_is_removed(at):
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    other_cv = RESUME.replace("Jane Doe", "John Smith").encode()
    jobs_box(at).set_value([("other_cv.txt", other_cv, TXT), jd(1)]).run()
    text = shown(at)
    assert "other_cv.txt looks like a resume, not a job post, so it was removed." in text
    assert "job1.txt:" in text and "other_cv.txt:" not in text
    assert not [b for b in at.button if "resume" in b.label.lower() and "use" in b.label.lower()]


def test_job_post_in_resume_box_is_removed(at):
    resume_box(at).upload("software_engineer.txt", JOB_POST.encode(), TXT).run()
    assert "looks like a job post, not a resume, so it was removed." in shown(at)
    assert not at.button  # no question, nothing to click
    assert not at.subheader  # nothing kept as resume or job post


def test_second_resume_asks_to_replace(at):
    resume_box(at).upload("cv1.txt", RESUME.encode(), TXT).run()
    other = RESUME.replace("Jane Doe", "Jane A. Doe").encode()
    resume_box(at).upload("cv2.txt", other, TXT).run()
    assert "Replace your current resume?" in shown(at)
    next(b for b in at.button if b.label == "Yes, replace").click().run()
    assert "cv2.txt:" in shown(at) and "cv1.txt:" not in shown(at)
