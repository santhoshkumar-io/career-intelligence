"""V9: file checks before any model call, and rate limits per network address (decision 0009)."""

import pytest

from core import limits
from core.upload import Upload, Uploads, check_real_type
from tests.fakes import FakeFiller
from tests.test_doc_type import JOB_POST, RESUME

TXT = "text/plain"

EXE = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00\xff\xff" + b"\x00" * 200  # a Windows program


def words(n: int, start: str = RESUME) -> str:
    """Text of exactly n words, starting with a real resume so only the length is wrong."""
    have = start.split()
    return " ".join(have + ["word"] * (n - len(have)))


# ---------- File checks (before any model call) ----------


def test_a_2001_word_resume_is_refused_before_any_model_call():
    filler = FakeFiller()
    up = Uploads(filler=filler)
    error = up.offer_resume(Upload("cv.txt", words(2001).encode()))
    assert error == ("cv.txt is too long (2,001 words). The limit is 2,000 words for a resume.")
    assert filler.calls == 0 and up.resume is None


def test_a_2000_word_resume_is_fine():
    filler = FakeFiller()
    up = Uploads(filler=filler)
    assert up.offer_resume(Upload("cv.txt", words(2000).encode())) is None
    assert filler.calls == 1


def test_a_job_post_may_have_2500_words_not_2501():
    filler = FakeFiller()
    up = Uploads(filler=filler)
    ok = Upload("a.txt", words(2500, JOB_POST).encode())
    long = Upload("b.txt", words(2501, "Job 2. " + JOB_POST).encode())
    result = up.offer_jobs([ok, long])
    assert result.errors == [
        "b.txt is too long (2,501 words). The limit is 2,500 words for a job post."
    ]
    assert filler.calls == 1 and len(up.jobs) == 1


def test_a_renamed_exe_saved_as_pdf_is_refused_before_any_model_call():
    filler = FakeFiller()
    up = Uploads(filler=filler)
    assert up.offer_resume(Upload("cv.pdf", EXE)) == "cv.pdf: this isn't a real PDF file."
    assert filler.calls == 0


@pytest.mark.parametrize(
    "data",
    [EXE, b"Jane Doe\x00\x00 resume", b"\x81\x8d\x8f\x90\x9d" * 10],  # NUL bytes; not text
)
def test_a_txt_that_isnt_text_is_refused(data):
    assert check_real_type("cv.txt", data) == "cv.txt: this isn't a real text file."


def test_real_files_pass_the_type_check():
    from tests.pdf_maker import make_pdf

    assert check_real_type("cv.pdf", make_pdf(["Jane Doe"])) is None
    assert check_real_type("cv.txt", "Jane Doe, café".encode()) is None
    assert check_real_type("cv.txt", "Jane Doe, café".encode("cp1252")) is None


# ---------- The limiter ----------


def test_the_101st_question_in_an_hour_is_refused_with_a_retry_time():
    clock = [0.0]
    q = limits.Limiter(limits.QUESTIONS_PER_HOUR, clock=lambda: clock[0])
    for i in range(100):
        clock[0] = i * 30.0  # one every 30 seconds, the first at 0:00
        assert q.take("1.2.3.4") is None
    clock[0] = 48 * 60  # 48 minutes after the first
    wait = q.take("1.2.3.4")
    assert wait == pytest.approx(12 * 60)  # the first frees up at 60:00
    assert limits.questions_refused(wait) == (
        "You've reached 100 questions this hour. Try again in 12 minutes."
    )
    assert q.take("5.6.7.8") is None  # another address has its own count
    clock[0] = 60 * 60 + 1
    assert q.take("1.2.3.4") is None  # the window slid on


def test_the_31st_upload_is_refused_and_a_batch_that_wont_fit_uses_nothing():
    clock = [0.0]
    u = limits.Limiter(limits.UPLOADS_PER_HOUR, clock=lambda: clock[0])
    assert u.take("ip", 28) is None
    clock[0] = 10 * 60
    assert u.take("ip", 5) == pytest.approx(50 * 60)  # refused whole: nothing used
    assert u.used("ip") == 28
    assert u.take("ip", 2) is None
    wait = u.take("ip")
    assert wait is not None
    assert limits.uploads_refused(wait) == (
        "You've reached 30 file uploads this hour. Try again in 50 minutes."
    )


def test_a_refund_gives_the_slot_back():
    u = limits.Limiter(2)
    u.take("ip", 2)
    u.refund("ip")
    assert u.take("ip") is None


def test_unknown_address_is_local():
    assert limits.key_for(None) == "local"
    assert limits.key_for("10.0.0.1") == "10.0.0.1"
