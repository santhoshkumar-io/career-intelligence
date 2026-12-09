from datetime import date
from unittest.mock import patch

from core.upload import MAX_FILE_BYTES, Upload, Uploads, check_file, check_job_count
from tests.fakes import FakeFiller, FakeMatcher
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
    up = Uploads(filler=FakeFiller())
    with patch("core.pipeline.read_file") as reader:
        result = up.offer_jobs([job(f"j{i}.txt", i) for i in range(6)])
    assert result.blocked.startswith("Up to 5 job posts")
    reader.assert_not_called()
    assert up.jobs == []


def test_limit_counts_job_posts_already_kept():
    up = Uploads(filler=FakeFiller())
    up.offer_jobs([job(f"j{i}.txt", i) for i in range(4)])
    assert up.offer_jobs([job("a.txt", 10), job("b.txt", 11)]).blocked
    assert len(up.jobs) == 4


# ---------- Job posts box ----------


def test_job_posts_are_kept():
    up = Uploads(filler=FakeFiller())
    result = up.offer_jobs([job("a.txt", 1), job("b.txt", 2)])
    assert [j.name for j in up.jobs] == ["a.txt", "b.txt"]
    assert result.skipped == [] and result.errors == []


def test_copies_of_a_job_post_are_removed():
    up = Uploads(filler=FakeFiller())
    a = job("a.txt", 1)
    result = up.offer_jobs([a, Upload("a copy.txt", a.data)])
    assert [j.name for j in up.jobs] == ["a.txt"]
    assert result.skipped == ["a copy.txt is the same file as a.txt, so it was removed."]


def test_copy_of_the_resume_is_removed():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    result = up.offer_jobs([Upload("cv.txt", CV1.data)])
    assert up.jobs == []
    assert result.skipped == ["cv.txt is the same file as your resume, so it was removed."]


def test_a_different_resume_in_job_box_is_removed():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    result = up.offer_jobs([CV2, job("real.txt", 1)])
    assert [j.name for j in up.jobs] == ["real.txt"]
    assert result.skipped[0].startswith("cv2.txt looks like a resume, not a job post")


def test_unreadable_job_post_is_an_error():
    up = Uploads(filler=FakeFiller())
    result = up.offer_jobs([Upload("scan.pdf", b"%PDF-1.4 damaged")])
    assert result.errors[0].startswith("scan.pdf: Can't read this file")
    assert up.jobs == []


def test_remove_job():
    up = Uploads(filler=FakeFiller())
    up.offer_jobs([job("a.txt", 1), job("b.txt", 2)])
    up.remove_job(up.jobs[0].id)
    assert [j.name for j in up.jobs] == ["b.txt"]


# ---------- Resume box ----------


def test_first_resume_is_kept():
    up = Uploads(filler=FakeFiller())
    assert up.offer_resume(CV1) is None
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_same_resume_again_changes_nothing():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    up.offer_resume(Upload("renamed.txt", CV1.data))
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_second_resume_asks_then_yes_replaces():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    up.offer_resume(CV2)
    assert up.resume.name == "cv1.txt" and up.pending_resume.name == "cv2.txt"
    up.replace_resume()
    assert up.resume.name == "cv2.txt" and up.pending_resume is None


def test_second_resume_no_keeps_current():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    up.offer_resume(CV2)
    up.keep_current_resume()
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


def test_unreadable_second_resume_does_not_ask():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    error = up.offer_resume(Upload("scan.pdf", b"%PDF-1.4 damaged"))
    assert error.startswith("scan.pdf: Can't read this file")
    assert up.pending_resume is None and up.resume.name == "cv1.txt"


def test_remove_resume():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    up.remove_resume()
    assert up.resume is None


# ---------- Job post in the resume box ----------


def test_job_post_in_resume_box_is_removed():
    up = Uploads(filler=FakeFiller())
    error = up.offer_resume(JD_IN_RESUME_BOX)
    assert error == (
        "software_engineer.txt looks like a job post, not a resume, so it was removed. "
        "Put job posts in the job posts box."
    )
    assert up.resume is None and up.pending_resume is None and up.jobs == []


def test_job_post_in_resume_box_leaves_current_resume_alone():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    assert up.offer_resume(JD_IN_RESUME_BOX) is not None
    assert up.resume.name == "cv1.txt" and up.pending_resume is None


# ---------- V2: GPT's second opinion ----------

RECIPE = Upload("recipe.txt", b"Banana bread. Ingredients: 3 bananas, 2 cups flour. Bake 60 min.")


def test_gpt_is_not_called_when_word_check_says_wrong_box():
    filler = FakeFiller()
    up = Uploads(filler=filler)
    up.offer_resume(JD_IN_RESUME_BOX)
    assert filler.calls == 0


def test_kept_files_have_their_form():
    up = Uploads(filler=FakeFiller())
    up.offer_resume(CV1)
    up.offer_jobs([job("a.txt", 1)])
    assert up.resume.form.document_type == "resume"
    assert up.jobs[0].form.document_type == "job_post"


def test_recipe_is_neither():
    up = Uploads(filler=FakeFiller(says={"Banana": "other"}))
    assert "doesn't look like a resume or a job post" in up.offer_resume(RECIPE)
    assert up.resume is None and up.unsure == []


def test_unclear_file_gpt_says_other_box_is_wrong_box():
    up = Uploads(filler=FakeFiller(says={"Banana": "job_post"}))
    assert "looks like a job post, not a resume" in up.offer_resume(RECIPE)


def test_disagreement_waits_for_the_user_then_yes_keeps():
    up = Uploads(filler=FakeFiller(says={"Jane Doe": "job_post"}))
    assert up.offer_resume(CV1) is None
    assert up.resume is None and up.unsure[0].question == "Is this your resume?"
    up.confirm_unsure(CV1.id)
    assert up.resume.name == "cv1.txt" and up.unsure == []


def test_disagreement_no_removes():
    up = Uploads(filler=FakeFiller(says={"Job 1.": "resume"}))
    up.offer_jobs([job("a.txt", 1)])
    assert up.unsure[0].question == "Is this a job post?"
    up.reject_unsure(up.unsure[0].file.id)
    assert up.jobs == [] and up.unsure == []


def test_files_waiting_on_a_question_count_toward_the_limit():
    up = Uploads(filler=FakeFiller(says={"Job 0.": "resume"}))
    up.offer_jobs([job(f"j{i}.txt", i) for i in range(5)])
    assert len(up.jobs) == 4 and len(up.unsure) == 1
    assert up.offer_jobs([job("extra.txt", 9)]).blocked


def test_gpt_error_is_a_message_and_nothing_is_kept():
    up = Uploads()  # real filler, but conftest blanks the key
    assert up.offer_resume(CV1) == "cv1.txt: No OpenAI API key. Add OPENAI_API_KEY to .env."
    assert up.resume is None


# ---------- V3: saved matches ----------


TODAY = date(2026, 12, 8)


def ready(matcher: FakeMatcher) -> Uploads:
    up = Uploads(filler=FakeFiller(), matcher=matcher)
    up.offer_resume(CV1)
    up.offer_jobs([job("a.txt", 1), job("b.txt", 2)])
    return up


def test_each_job_is_matched_once():
    matcher = FakeMatcher()
    up = ready(matcher)
    up.run_matches()
    up.run_matches()
    assert matcher.calls == 2 and up.to_match() == []


def test_new_job_post_matches_only_that_one():
    matcher = FakeMatcher()
    up = ready(matcher)
    up.run_matches()
    up.offer_jobs([job("c.txt", 3)])
    up.run_matches()
    assert matcher.calls == 3


def test_a_new_resume_is_matched_at_upload_before_replace_is_answered():
    """V10: the kept jobs are matched against the new resume straight away, from its text."""
    matcher = FakeMatcher()
    up = ready(matcher)
    up.run_matches()
    up.offer_resume(CV2)
    assert matcher.calls == 4  # 2 for the first resume, 2 for the new one, already
    up.replace_resume()
    assert up.to_match() == []
    assert all(k[0] == up.resume.id for k in up.matches)  # old resume's results dropped


def test_keeping_the_current_resume_drops_the_new_ones_matches():
    matcher = FakeMatcher()
    up = ready(matcher)
    up.run_matches()
    up.offer_resume(CV2)
    new_id = up.pending_resume.id
    up.keep_current_resume()
    assert not any(k[0] == new_id for k in up.matches)
    assert up.to_match() == [] and matcher.calls == 4


def test_removed_job_drops_out_of_the_fit():
    up = ready(FakeMatcher())
    up.run_matches()
    up.remove_job(up.jobs[0].id)
    assert [r.job.name for r in up.fit(TODAY)] == ["b.txt"]


def test_saved_results_give_the_same_score_every_time():
    up = ready(FakeMatcher({"SQL": "partly"}))
    up.run_matches()
    first = [r.card for r in up.fit(TODAY)]
    assert all([r.card for r in up.fit(TODAY)] == first for _ in range(10))


def test_match_error_is_kept_per_job_and_retry_clears_it():
    matcher = FakeMatcher(fail=1)
    up = ready(matcher)
    up.run_matches()
    rows = up.fit(TODAY)
    assert sum(r.error is not None for r in rows) == 1
    failed = next(r for r in rows if r.error).job.id
    assert up.to_match() == []  # an error isn't retried by itself
    up.retry_match(failed)
    up.run_matches()
    assert all(r.card for r in up.fit(TODAY))
