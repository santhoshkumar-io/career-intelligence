"""V10: the upload pipeline, with fake async models that take fixed times (decision 0010).

Time is scaled: 0.1 s here stands for about 1 s of a real call.
"""

import asyncio
import re
import time
from datetime import date

import pytest

from core import pipeline, search
from core.forms import FormError
from core.models import JobEntry, JobForm, ResumeForm, SkillMatch
from core.score import score
from core.upload import Upload, Uploads
from tests.test_doc_type import JOB_POST
from tests.test_pieces import SAMPLE

TODAY = date(2026, 12, 9)


def job_upload(n: int) -> Upload:
    return Upload(f"job{n}.txt", f"Job {n}. {JOB_POST}".encode())


RESUME = Upload("cv.txt", SAMPLE.encode())


class SlowModels:
    """Fake async models. Each call sleeps a fixed time and records (name, start, end).
    `fail` holds job numbers whose form fails, as if OpenAI were down."""

    def __init__(
        self,
        job_form: dict[int, float] | float = 0.30,
        resume_form: float = 0.40,
        match: float = 0.35,
        embed: float = 0.05,
        fail: set[int] | None = None,
    ):
        self.job_form, self.resume_form = job_form, resume_form
        self.match, self.embed_s = match, embed
        self.fail = set(fail or ())
        self.events: list[tuple[str, float, float]] = []
        self.running = self.most = 0
        self.t0 = time.perf_counter()

    async def _sleep(self, name: str, seconds: float) -> None:
        start = time.perf_counter() - self.t0
        self.running += 1
        self.most = max(self.most, self.running)
        try:
            await asyncio.sleep(seconds)
        finally:
            self.running -= 1
            self.events.append((name, start, time.perf_counter() - self.t0))

    def at(self, name: str) -> tuple[float, float]:
        return next((s, e) for n, s, e in self.events if n == name)

    async def fill_resume(self, text: str) -> ResumeForm:
        await self._sleep("resume_form", self.resume_form)
        return ResumeForm(
            document_type="resume",
            type_reason="fake",
            skills=["Python"],
            jobs=[JobEntry(title="Dev", company="Acme", start="2020-01", end="present",
                           summary="s")],
            projects=[],
            education=[],
        )

    async def fill_job(self, text: str) -> JobForm:
        n = int(re.match(r"Job (\d+)\.", text).group(1))
        wait = self.job_form[n] if isinstance(self.job_form, dict) else self.job_form
        await self._sleep(f"form {n}", wait)
        if n in self.fail:
            raise FormError("Couldn't reach OpenAI. Check the internet connection.", ours=True)
        return JobForm(
            document_type="job_post",
            type_reason="fake",
            title=f"Role {n}",
            company="Acme",
            must_have=["Python", "SQL"],
            nice_to_have=["AWS"],
            years_needed=3,
            duties=["d"],
        )

    async def match_job(self, resume_text: str, form: JobForm) -> list[SkillMatch]:
        n = form.title.split()[-1]
        await self._sleep(f"match {n}", self.match)
        return [
            SkillMatch(skill="Python", kind="must", verdict="yes", proof="Python"),
            SkillMatch(skill="SQL", kind="must", verdict="partly", proof="SQL"),
            SkillMatch(skill="AWS", kind="nice", verdict="no"),
        ]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        await self._sleep("embed", self.embed_s)
        return [[float(len(t) % 7), 1.0] for t in texts]


def uploads(models: SlowModels) -> Uploads:
    return Uploads(filler=models, matcher=models, embedder=models.embed)


@pytest.fixture(autouse=True)
def clean_store():
    search.warm_up()  # as the app does at start: loading Chroma is a one-time cost
    if search._warming is not None:
        search._warming.join()
    search.reset()
    yield
    search.reset()


# ---------- Timing ----------


def test_a_full_set_runs_at_the_same_time_not_one_after_another():
    models = SlowModels()
    up = uploads(models)
    started = time.perf_counter()
    report = up.offer(RESUME, [job_upload(n) for n in range(1, 6)])
    took = time.perf_counter() - started

    assert report.errors == [] and report.resume == []
    assert up.resume is not None and len(up.jobs) == 5
    assert all(r.card is not None for r in up.fit(TODAY))  # every job scored
    longest_chain = 0.30 + 0.35  # a job form, then its match
    one_after_another = 5 * 0.30 + 0.40 + 5 * 0.35 + 0.05
    # The floor proves the fake delays ran; Windows sleeps can end a few ms early, hence 0.03.
    assert longest_chain - 0.03 <= took < longest_chain + 0.25, took
    assert took < one_after_another / 4
    print(f"\nfull set {took:.2f} s, chain {longest_chain:.2f}, one by one {one_after_another:.2f}")


def test_at_most_7_calls_run_at_once():
    models = SlowModels()
    uploads(models).offer(RESUME, [job_upload(n) for n in range(1, 6)])
    assert models.most == pipeline.CONCURRENCY == 7  # 5 job forms + resume form + embedding


def test_the_cap_holds_when_it_is_lower(monkeypatch):
    monkeypatch.setattr(pipeline, "CONCURRENCY", 2)
    models = SlowModels(job_form=0.05, resume_form=0.05, match=0.05, embed=0.05)
    uploads(models).offer(RESUME, [job_upload(n) for n in range(1, 6)])
    assert models.most == 2


def test_each_match_starts_right_after_its_own_form_not_after_all_forms():
    forms = {1: 0.10, 2: 0.20, 3: 0.30, 4: 0.40, 5: 0.50}
    models = SlowModels(job_form=forms, match=0.10)
    uploads(models).offer(RESUME, [job_upload(n) for n in range(1, 6)])
    last_form_end = max(models.at(f"form {n}")[1] for n in forms)
    for n in forms:
        form_end = models.at(f"form {n}")[1]
        match_start = models.at(f"match {n}")[0]
        assert 0 <= match_start - form_end < 0.05, (n, form_end, match_start)
    assert models.at("match 1")[0] < last_form_end  # job 1 is matched while job 5 is filled


def test_matching_does_not_wait_for_the_resume_form():
    models = SlowModels(job_form=0.05, resume_form=0.50, match=0.05)
    uploads(models).offer(RESUME, [job_upload(1)])
    assert models.at("match 1")[0] < models.at("resume_form")[1]


def test_the_resume_is_embedded_at_upload_beside_the_forms():
    models = SlowModels()
    up = uploads(models)
    up.offer(RESUME, [job_upload(1)])
    assert search.has(up.session_id, up.resume.id)
    assert models.at("embed")[0] < 0.05  # it started with the forms

    def no_more_embedding(texts):
        assert len(texts) == 1, "the pieces were embedded again"
        return [[1.0, 1.0]]

    search.top_pieces(up.session_id, up.resume.id, SAMPLE, "AWS?", embedder=no_more_embedding)


# ---------- Failures ----------


def test_one_failed_job_form_leaves_the_others_scored_and_can_be_retried():
    models = SlowModels(fail={3})
    up = uploads(models)
    report = up.offer(RESUME, [job_upload(n) for n in range(1, 6)])
    assert report.errors == ["job3.txt: Couldn't reach OpenAI. Check the internet connection."]
    assert [j.label for j in up.jobs] == [f"Role {n} at Acme" for n in (1, 2, 4, 5)]
    assert all(r.card is not None for r in up.fit(TODAY))
    assert [f.upload.name for f in up.failed] == ["job3.txt"]
    assert up.our_failures == 1  # its upload slot is given back
    assert up.job_slots_used() == 5  # it still holds its slot while it waits for Retry

    models.fail.clear()
    retry = up.retry_failed(up.failed[0].upload.id)
    assert retry.errors == [] and up.failed == []
    assert len(up.jobs) == 5 and all(r.card is not None for r in up.fit(TODAY))


def test_a_failed_match_does_not_block_the_others():
    class OneBadMatch(SlowModels):
        async def match_job(self, resume_text, form):
            if form.title == "Role 2":
                raise FormError("Couldn't match this job. Try again.")
            return await super().match_job(resume_text, form)

    up = uploads(OneBadMatch(job_form=0.01, resume_form=0.01, match=0.01))
    up.offer(RESUME, [job_upload(n) for n in range(1, 4)])
    rows = {r.job.label: r for r in up.fit(TODAY)}
    assert rows["Role 2 at Acme"].error == "Couldn't match this job. Try again."
    assert rows["Role 1 at Acme"].card and rows["Role 3 at Acme"].card


# ---------- Rules around the parallel run ----------


def test_a_file_uploaded_again_after_removal_reuses_its_form():
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01)
    up = uploads(models)
    up.offer(RESUME, [job_upload(1)])
    up.remove_job(up.jobs[0].id)
    calls_before = sum(1 for n, _, _ in models.events if n == "form 1")
    up.offer(jobs=[job_upload(1)])
    assert sum(1 for n, _, _ in models.events if n == "form 1") == calls_before == 1
    assert len(up.jobs) == 1


def test_an_unsure_job_is_matched_only_after_yes():
    class Unsure(SlowModels):
        async def fill_job(self, text):
            form = await super().fill_job(text)
            return form.model_copy(update={"document_type": "other"})  # GPT disagrees

    models = Unsure(job_form=0.01, resume_form=0.01, match=0.01)
    up = uploads(models)
    up.offer(RESUME, [job_upload(1)])
    assert len(up.unsure) == 1 and not any(n.startswith("match") for n, _, _ in models.events)
    up.confirm_unsure(up.unsure[0].file.id)
    up.run_matches()
    assert [n for n, _, _ in models.events if n.startswith("match")] == ["match 1"]


def test_a_resume_that_is_not_kept_drops_its_matches_and_search_pieces():
    class NotAResume(SlowModels):
        async def fill_resume(self, text):
            form = await super().fill_resume(text)
            return form.model_copy(update={"document_type": "job_post"})

    models = NotAResume(job_form=0.01, resume_form=0.05, match=0.01, embed=0.01)
    up = uploads(models)
    report = up.offer(RESUME, [job_upload(1)])
    assert report.resume == [] and up.resume is None
    assert [u.box for u in up.unsure] == ["resume"]  # "Is this your resume?"
    assert any(k[0] == RESUME.id for k in up.matches)  # matched from its text meanwhile
    up.reject_unsure(up.unsure[0].file.id)  # "No, remove it"
    assert up.matches == {} and search.names(up.session_id) == []


# ---------- Scores ----------


def test_scores_are_the_same_as_before_v10_for_the_same_matches():
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01)
    up = uploads(models)
    up.offer(RESUME, [job_upload(1), job_upload(2)])
    for row in up.fit(TODAY):
        # what core/score.py gives for those saved matches, exactly as before V10
        expected = score(row.matches, row.job.form.years_needed, up.resume.form.jobs, TODAY)
        assert row.card == expected
    again = uploads(SlowModels(job_form=0.01, resume_form=0.01, match=0.01))
    again.offer(RESUME, [job_upload(1), job_upload(2)])
    assert [r.card for r in again.fit(TODAY)] == [r.card for r in up.fit(TODAY)]
