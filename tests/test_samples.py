"""The files in samples/ match the made-up test files, so the README's expected results hold.

If this fails, rebuild them: python -m tests.make_samples
"""

import pytest

from core.doc_type import word_check
from core.pieces import cut
from core.read import read_file
from tests.make_samples import FIXTURES, JOBS, RESUME, SAMPLES, resume_pdf


def words(text: str) -> str:
    return " ".join(text.split())


def test_the_sample_resume_pdf_reads_as_the_test_resume():
    data = (SAMPLES / "sample_resume.pdf").read_bytes()
    got = read_file("sample_resume.pdf", data)
    fixture = (FIXTURES / RESUME).read_text(encoding="utf-8")
    assert words(got.text) == words(fixture)
    assert word_check(got.text).verdict == "resume"


def test_the_sample_resume_pdf_is_up_to_date():
    fixture = (FIXTURES / RESUME).read_text(encoding="utf-8")
    assert (SAMPLES / "sample_resume.pdf").read_bytes() == resume_pdf(fixture)


def test_the_pdf_resume_cuts_into_the_same_pieces_as_the_test_resume():
    data = (SAMPLES / "sample_resume.pdf").read_bytes()
    fixture = (FIXTURES / RESUME).read_text(encoding="utf-8")
    pdf_labels = [p.label for p in cut(read_file("sample_resume.pdf", data).text)]
    assert pdf_labels == [p.label for p in cut(fixture)]


@pytest.mark.parametrize("sample, fixture", JOBS.items())
def test_the_sample_job_posts_are_the_test_job_posts(sample, fixture):
    assert (SAMPLES / sample).read_bytes() == (FIXTURES / fixture).read_bytes()
    assert word_check((SAMPLES / sample).read_text(encoding="utf-8")).verdict == "job_post"
