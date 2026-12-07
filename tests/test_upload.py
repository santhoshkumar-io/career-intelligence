from unittest.mock import patch

from core.upload import MAX_FILE_BYTES, Upload, Uploads, check_file, check_job_count
from tests.test_doc_type import JOB_POST, RESUME

CV1 = Upload("cv1.txt", RESUME.encode())
CV2 = Upload("cv2.txt", RESUME.replace("Jane Doe", "Jane A. Doe").encode())
JD_IN_RESUME_BOX = Upload("software_engineer.txt", JOB_POST.encode())


def job(name: str, n: int) -> Upload:
    return Upload(name, f"Job {n}. {JOB_POST}".encode())


# ---------- File checks ----------


def test_pdf_and_txt_are_accepted():
    assert check_file("resume.pdf", 1000) is None
    assert check_file("job.TXT", 1000) is None


def test_other_types_are_refused():
    assert check_file("resume.docx", 1000) == "resume.docx: only PDF or .txt files"
    assert check_file("noextension", 1000) is not None


def test_size_limit():
    assert check_file("big.pdf", MAX_FILE_BYTES) is None
    assert check_file("big.pdf", MAX_FILE_BYTES + 1) == "big.pdf: must be under 5 MB"


def test_empty_file_is_refused():
    assert check_file("empty.txt", 0) == "empty.txt: the file is empty"


# ---------- Job post count ----------


def test_five_job_posts_allowed_six_blocked():
    assert check_job_count(0, 5) is None
    assert check_job_count(0, 6) == "Up to 5 job posts. You added 6. Remove 1 to continue."
    assert check_job_count(3, 3) == (
        "Up to 5 job posts. You have 3 already and added 3. Remove 1 to continue."
    )


def test_six_job_posts_are_not_read_or_kept():
    up = Uploads()
    with patch("core.upload.read_file") as reader:
        result = up.offer_jobs([job(f"j{i}.txt", i) for i in range(6)])
    assert result.blocked.startswith("Up to 5 job posts")
    reader.assert_not_called()
    assert up.jobs == []


def test_limit_counts_job_posts_already_kept():
    up = Uploads()
    up.offer_jobs([job(f"j{i}.txt", i) for i in range(4)])
    assert up.offer_jobs([job("a.txt", 10), job("b.txt", 11)]).blocked
    assert len(up.jobs) == 4


# ---------- Job posts box ----------


def test_job_posts_are_kept():
    up = Uploads()
    result = up.offer_jobs([job("a.txt", 1), job("b.txt", 2)])
    assert [j.name for j in up.jobs] == ["a.txt", "b.txt"]
    assert result.skipped == [] and result.errors == []


def test_copies_of_a_job_post_are_removed():
    up = Uploads()
    a = job("a.txt", 1)
    result = up.offer_jobs([a, Upload("a copy.txt", a.data)])
    assert [j.name for j in up.jobs] == ["a.txt"]
    assert result.skipped == ["a copy.txt is the same file as a.txt, so it was removed."]


def test_copy_of_the_resume_is_removed():
    up = Uploads()
    up.offer_resume(CV1)
    result = up.offer_jobs([Upload("cv.txt", CV1.data)])
    assert up.jobs == []
    assert result.skipped == ["cv.txt is the same file as your resume, so it was removed."]


def test_a_different_resume_in_job_box_is_removed():
    up = Uploads()
    up.offer_resume(CV1)
    result = up.offer_jobs([CV2, job("real.txt", 1)])
    assert [j.name for j in up.jobs] == ["real.txt"]
    assert result.skipped[0].startswith("cv2.txt looks like a resume, not a job post")


def test_unreadable_job_post_is_an_error():
    up = Uploads()
    result = up.offer_jobs([Upload("scan.pdf", b"not a pdf")])
    assert result.errors[0].startswith("scan.pdf: Can't read this file")
    assert up.jobs == []


def test_remove_job():
    up = Uploads()
    up.offer_jobs([job("a.txt", 1), job("b.txt", 2)])
    up.remove_job(up.jobs[0].id)
    assert [j.name for j in up.jobs] == ["b.txt"]


# ---------- Resume box ----------


def test_first_resume_is_kept():
    up = Uploads()
    assert up.offer_resume(CV1) is None
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_same_resume_again_changes_nothing():
    up = Uploads()
    up.offer_resume(CV1)
    up.offer_resume(Upload("renamed.txt", CV1.data))
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_second_resume_asks_then_yes_replaces():
    up = Uploads()
    up.offer_resume(CV1)
    up.offer_resume(CV2)
    assert up.resume.name == "cv1.txt" and up.pending_resume.name == "cv2.txt"
    up.replace_resume()
    assert up.resume.name == "cv2.txt" and up.pending_resume is None


def test_second_resume_no_keeps_current():
    up = Uploads()
    up.offer_resume(CV1)
    up.offer_resume(CV2)
    up.keep_current_resume()
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_unreadable_second_resume_does_not_ask():
    up = Uploads()
    up.offer_resume(CV1)
    error = up.offer_resume(Upload("scan.pdf", b"not a pdf"))
    assert error.startswith("scan.pdf: Can't read this file")
    assert up.pending_resume is None and up.resume.name == "cv1.txt"


def test_remove_resume():
    up = Uploads()
    up.offer_resume(CV1)
    up.remove_resume()
    assert up.resume is None


# ---------- Job post in the resume box ----------


def test_job_post_in_resume_box_is_removed():
    up = Uploads()
    error = up.offer_resume(JD_IN_RESUME_BOX)
    assert error == (
        "software_engineer.txt looks like a job post, not a resume, so it was removed. "
        "Put job posts in the job posts box."
    )
    assert up.resume is None and up.pending_resume is None and up.jobs == []


def test_job_post_in_resume_box_leaves_current_resume_alone():
    up = Uploads()
    up.offer_resume(CV1)
    assert up.offer_resume(JD_IN_RESUME_BOX) is not None
    assert up.resume.name == "cv1.txt" and up.pending_resume is None
