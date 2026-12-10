"""Upload rules: which files the app takes, and what it keeps for the session.

No web framework here. The API hands files in and shows the messages that come back.
Each kept file is checked twice for its type (word check, then GPT) and gets a filled form.
"""

import asyncio
import hashlib
import re
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import TYPE_CHECKING, Any

from core import forms, match, search, usage
from core.doc_type import Box
from core.log import log_action
from core.models import JobForm, ResumeForm, SkillMatch
from core.score import ScoreCard, score
from core.session import new_id

if TYPE_CHECKING:
    from core.pipeline import OnEvent, Report

ALLOWED_TYPES = ("pdf", "txt")
MAX_FILE_MB = 5
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_JOB_POSTS = 5
# V9: counted in words after reading, checked before any model call.
MAX_WORDS: dict[str, int] = {"resume": 2000, "jobs": 2500}
WHAT: dict[str, str] = {"resume": "a resume", "jobs": "a job post"}


def check_file(name: str, size: int) -> str | None:
    """Return an error message for a file the app won't take, or None if it's fine."""
    if Path(name).suffix.lower().lstrip(".") not in ALLOWED_TYPES:
        return f"{name}: only PDF or .txt files"
    if size > MAX_FILE_BYTES:
        return f"{name}: must be under {MAX_FILE_MB} MB"
    if size == 0:
        return f"{name}: the file is empty"
    return None


def check_real_type(name: str, data: bytes) -> str | None:
    """The file really is what its name says (V9): a PDF starts with "%PDF-"; a text file
    decodes as text and has no NUL bytes. A renamed .exe is refused here, unread."""
    kind = Path(name).suffix.lower()
    if kind == ".pdf" and not data.startswith(b"%PDF-"):
        return f"{name}: this isn't a real PDF file."
    if kind == ".txt" and (b"\x00" in data or not _decodes(data)):
        return f"{name}: this isn't a real text file."
    return None


def _decodes(data: bytes) -> bool:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            data.decode(encoding)
            return True
        except UnicodeDecodeError:
            continue
    return False


def check_words(box: Box, name: str, text: str) -> str | None:
    """The length limit (V9): 2,000 words for a resume, 2,500 for a job post."""
    n = len(text.split())
    limit = MAX_WORDS[box]
    if n <= limit:
        return None
    return f"{name} is too long ({n:,} words). The limit is {limit:,} words for {WHAT[box]}."


def check_job_count(have: int, adding: int) -> str | None:
    """The 5-job-post rule. Checked before any file in the batch is read."""
    extra = have + adding - MAX_JOB_POSTS
    if extra <= 0:
        return None
    if have:
        return (
            f"Up to {MAX_JOB_POSTS} job posts. You have {have} already and added {adding}. "
            f"Remove {extra} to continue."
        )
    return f"Up to {MAX_JOB_POSTS} job posts. You added {adding}. Remove {extra} to continue."


def file_id(data: bytes) -> str:
    """Same contents → same id, whatever the file is called."""
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Upload:
    """A file as it arrives from an upload box."""

    name: str
    data: bytes

    @property
    def id(self) -> str:
        return file_id(self.data)


QUESTION: dict[Box, str] = {"resume": "Is this your resume?", "jobs": "Is this a job post?"}


def wrong_box_message(box: Box, name: str) -> str:
    if box == "resume":
        return (
            f"{name} looks like a job post, not a resume, so it was removed. "
            "Put job posts in the job posts box."
        )
    return (
        f"{name} looks like a resume, not a job post, so it was removed. "
        "Put your resume in the resume box."
    )


def neither_message(name: str) -> str:
    return f"{name}: this doesn't look like a resume or a job post, so it was removed."


@dataclass(frozen=True)
class KeptFile:
    """A file the app has read, checked and kept, with its filled form."""

    name: str
    id: str
    text: str
    form: ResumeForm | JobForm | None = None
    label: str = ""  # job posts only: the fixed name the screen and chat use (V9)


def base_label(job: KeptFile) -> str:
    """"{title} at {company}", the title alone with no company, the file name with no title."""
    form = job.form
    title = form.title.strip() if isinstance(form, JobForm) and form.title else ""
    company = form.company.strip() if isinstance(form, JobForm) and form.company else ""
    if title and company:
        return f"{title} at {company}"
    return title or job.name


@dataclass(frozen=True)
class Removed:
    """A job post the user removed this session. Chat refuses to answer about it (V9)."""

    id: str
    label: str


@dataclass(frozen=True)
class Unsure:
    """A file where the word check and GPT disagree. The screen asks QUESTION[box]."""

    box: Box
    file: KeptFile

    @property
    def question(self) -> str:
        return QUESTION[self.box]


@dataclass(frozen=True)
class JobResult:
    blocked: str | None = None  # set → nothing in the batch was read or kept
    errors: list[str] = field(default_factory=list)  # files that couldn't be read or filled
    skipped: list[str] = field(default_factory=list)  # copies and wrong-box files, left out


@dataclass(frozen=True)
class Failed:
    """A file whose form couldn't be filled (OpenAI down, a broken reply). Shown with Retry."""

    box: Box
    upload: Upload
    message: str


@dataclass
class Uploads:
    """Everything uploaded this session: one resume and up to 5 job posts.

    `filler` fills the forms (core.forms), `matcher` matches skills (core.match), and
    `embedder` embeds resume pieces (core.search). Tests swap in fakes, plain or async.
    Files are taken in by `offer`, which runs the upload pipeline (core/pipeline.py, V10).
    """

    resume: KeptFile | None = None
    session_id: str = field(default_factory=new_id)  # the tab that owns these files (V9)
    pending_resume: KeptFile | None = None  # waiting on "Replace your current resume?"
    jobs: list[KeptFile] = field(default_factory=list)
    unsure: list[Unsure] = field(default_factory=list)  # waiting on QUESTION[box]
    filler: Any = forms
    matcher: Any = match
    embedder: Any = None  # None: core.search.embed_async
    # Saved match results, per (resume id, job id). Scores are worked out from these, so the
    # same saved results always give the same score and re-scoring never calls GPT.
    matches: dict[tuple[str, str], list[SkillMatch]] = field(default_factory=dict)
    match_errors: dict[tuple[str, str], str] = field(default_factory=dict)
    removed: list[Removed] = field(default_factory=list)  # job posts removed this session (V9)
    # Files that failed on our side (OpenAI down, timeout, server error) since the screen last
    # looked. Their upload slots are given back (V9, decision 0009).
    our_failures: int = 0
    # V10: forms already filled this session, by file id. A file uploaded again after removal
    # reuses its form instead of calling the model again.
    forms: dict[str, Any] = field(default_factory=dict)
    failed: list[Failed] = field(default_factory=list)  # forms that failed: shown with Retry

    def _all_ids(self) -> dict[str, str]:
        """id → what to call it in a "same file as" message."""
        ids = {j.id: j.name for j in self.jobs}
        ids |= {u.file.id: u.file.name for u in self.unsure}
        for f in (self.resume, self.pending_resume):
            if f:
                ids[f.id] = "your resume"
        return ids

    # ---------- Taking files in (V10: all at once) ----------

    def offer(
        self,
        resume: Upload | None = None,
        jobs: list[Upload] | None = None,
        *,
        on_event: "OnEvent" = None,
        request_id: str | None = None,
    ) -> "Report":
        """Take a resume and/or a batch of job posts in one go.

        Code checks run first for every file. Then the forms, the resume's search pieces and
        the matches run at the same time (core/pipeline.py). Too many job posts → the whole
        batch is refused unread.

        `on_event` gets a pipeline.Progress for each step of each file (V15: the API streams
        them). `request_id` is used for the log lines (V14: the API's X-Request-ID).
        """
        from core import pipeline

        tell = pipeline.tell

        jobs = list(jobs or [])
        report = pipeline.Report()
        offered = [u.id for u in ([resume] if resume else []) + jobs]
        self.failed = [f for f in self.failed if f.upload.id not in offered]  # a retry
        blocked = check_job_count(self.job_slots_used(), len(jobs)) if jobs else None
        if blocked:
            report.blocked = blocked
            return report

        ids = self._all_ids()
        resume_checked = None
        if resume is not None:
            same = ids.get(resume.id)
            if same and same != "your resume":
                report.resume.append(f"{resume.name} is the same file as {same}.")
                tell(on_event, "removed", "resume", resume.id, resume.name, report.resume[-1])
            elif not same:
                got = pipeline.check(self, "resume", resume)
                if isinstance(got, pipeline.Outcome):
                    report.resume.append(got.message)
                    stage = "removed" if got.kind == "removed" else "failed"
                    tell(on_event, stage, "resume", resume.id, resume.name, got.message)
                else:
                    resume_checked = got
                    ids[resume.id] = "your resume"
                    tell(on_event, "checked", "resume", resume.id, resume.name)
        job_checked = []
        for upload in jobs:
            same = ids.get(upload.id)
            if same:
                copy = f"{upload.name} is the same file as {same}, so it was removed."
                report.skipped.append(copy)
                tell(on_event, "removed", "jobs", upload.id, upload.name, copy)
                continue
            got = pipeline.check(self, "jobs", upload)
            if isinstance(got, pipeline.Outcome):
                (report.errors if got.kind == "error" else report.skipped).append(got.message)
                stage = "failed" if got.kind == "error" else "removed"
                tell(on_event, stage, "jobs", upload.id, upload.name, got.message)
                continue
            ids[upload.id] = upload.name
            job_checked.append(got)
            tell(on_event, "checked", "jobs", upload.id, upload.name)

        if resume_checked is None and not job_checked:
            return report
        models = pipeline.models_for(self)
        with usage.action("upload", self.session_id, request_id) as used:  # V12: one line
            resume_out, job_outs = asyncio.run(
                pipeline.run(self, resume_checked, job_checked, models, on_event=on_event)
            )
            outs = [o for o in [resume_out, *job_outs] if o is not None]
            failed = sum(o.kind in ("error", "failed") for o in outs)
            log_action(
                request_id=used.request_id,
                session_id=used.session_id,
                action="upload",
                model_calls=used.calls,
                input_tokens=used.input_tokens,
                output_tokens=used.output_tokens,
                cost_usd=used.cost_usd(),
                seconds=usage.seconds_since(used),
                error="some files failed" if failed else None,
                files=len(outs),
                kept=sum(o.kind in ("keep", "ask") for o in outs),
                failed=failed,
            )
        self._apply(resume_out, job_outs, report)
        for out in [o for o in [resume_out, *job_outs] if o is not None]:
            stage = {"keep": "kept", "ask": "ask", "removed": "removed"}.get(out.kind, "failed")
            tell(on_event, stage, out.box, out.upload.id, out.upload.name, out.message)
        return report

    def _apply(self, resume_out, job_outs, report) -> None:
        """Keep, ask about, or set aside each file, in upload order (so labels follow it)."""
        if resume_out is not None:
            if resume_out.kind == "keep":
                self._take_resume(resume_out.kept)
            elif resume_out.kind == "ask":
                self.unsure.append(Unsure("resume", resume_out.kept))
            else:
                report.resume.append(resume_out.message)
                self._forget_resume(resume_out.upload.id)
                self._set_aside(resume_out)
        for out in job_outs:
            if out.kind == "keep":
                self._add_job(out.kept)
            elif out.kind == "ask":
                self.unsure.append(Unsure("jobs", out.kept))
            elif out.kind == "removed":
                report.skipped.append(out.message)
            else:
                report.errors.append(out.message)
                self._set_aside(out)

    def _set_aside(self, out) -> None:
        if out.kind == "failed":
            self.failed.append(Failed(out.box, out.upload, out.message))
            if out.ours:
                self.our_failures += 1

    def _forget_resume(self, resume_id: str) -> None:
        """A resume that isn't kept: drop its matches and its search pieces."""
        self.matches = {k: v for k, v in self.matches.items() if k[0] != resume_id}
        self.match_errors = {k: v for k, v in self.match_errors.items() if k[0] != resume_id}
        search.drop(self.session_id, resume_id)

    def retry_failed(
        self,
        file_id: str,
        *,
        on_event: "OnEvent" = None,
        request_id: str | None = None,
    ) -> "Report":
        """Retry a file whose form failed."""
        found = next((f for f in self.failed if f.upload.id == file_id), None)
        if found is None:
            from core.pipeline import Report

            return Report()
        given = {"on_event": on_event, "request_id": request_id}
        if found.box == "resume":
            return self.offer(resume=found.upload, **given)
        return self.offer(jobs=[found.upload], **given)

    def drop_failed(self, file_id: str) -> None:
        self.failed = [f for f in self.failed if f.upload.id != file_id]

    # ---------- Resume box ----------

    def offer_resume(self, upload: Upload) -> str | None:
        """Take a file from the resume box. Returns a message for the user, or None."""
        report = self.offer(resume=upload)
        return report.resume[0] if report.resume else None

    def _take_resume(self, kept: KeptFile) -> None:
        if self.resume is None:
            self.resume = kept
        else:
            self.pending_resume = kept  # the screen asks "Replace your current resume?"

    def replace_resume(self) -> None:
        if self.pending_resume:
            old = self.resume
            self.resume, self.pending_resume = self.pending_resume, None
            if old is not None:
                self._forget_resume(old.id)

    def keep_current_resume(self) -> None:
        if self.pending_resume:
            self._forget_resume(self.pending_resume.id)
        self.pending_resume = None

    def remove_resume(self) -> None:
        for f in (self.resume, self.pending_resume):
            if f is not None:
                self._forget_resume(f.id)
        self.resume = self.pending_resume = None

    # ---------- Job posts box ----------

    def job_slots_used(self) -> int:
        """Kept, waiting on a question, or waiting on Retry: each holds a job post slot."""
        waiting = sum(u.box == "jobs" for u in self.unsure)
        return len(self.jobs) + waiting + sum(f.box == "jobs" for f in self.failed)

    def offer_jobs(self, uploads: list[Upload]) -> JobResult:
        """Take a batch from the job posts box. Too many → the whole batch is refused unread."""
        report = self.offer(jobs=uploads)
        return JobResult(blocked=report.blocked, errors=report.errors, skipped=report.skipped)

    def _add_job(self, kept: KeptFile) -> None:
        """Keep a job post under a fixed label. A repeated label gets " (2)", " (3)" in upload
        order. The label never changes while the job is kept (V9, decision 0011)."""
        base = base_label(kept)
        taken = {j.label for j in self.jobs}
        label, n = base, 2
        while label in taken:
            label, n = f"{base} ({n})", n + 1
        self.removed = [r for r in self.removed if r.id != kept.id]  # it's back
        self.jobs.append(replace(kept, label=label))

    def remove_job(self, job_id: str) -> None:
        gone = [j for j in self.jobs if j.id == job_id]
        self.jobs = [j for j in self.jobs if j.id != job_id]
        for job in gone:
            self.removed.append(Removed(job.id, job.label))

    def job_by_label(self, label: str) -> KeptFile | None:
        """The kept job with this label, ignoring capitals and spacing."""
        want = _norm(label)
        return next((j for j in self.jobs if _norm(j.label) == want), None)

    def removed_by_label(self, label: str) -> Removed | None:
        want = _norm(label)
        return next((r for r in reversed(self.removed) if _norm(r.label) == want), None)

    def job_by_id(self, job_id: str | None) -> KeptFile | None:
        return next((j for j in self.jobs if j.id == job_id), None)

    # ---------- Questions for unsure files ----------

    def _pop_unsure(self, file_id: str) -> Unsure | None:
        found = next((u for u in self.unsure if u.file.id == file_id), None)
        if found:
            self.unsure.remove(found)
        return found

    def confirm_unsure(self, file_id: str) -> None:
        """Yes: keep it in the box it was put in."""
        found = self._pop_unsure(file_id)
        if not found:
            return
        if found.box == "resume":
            self._take_resume(found.file)
        else:
            self._add_job(found.file)  # its slot was already counted

    def reject_unsure(self, file_id: str) -> None:
        """No: remove it."""
        found = self._pop_unsure(file_id)
        if found and found.box == "resume":
            self._forget_resume(found.file.id)

    # ---------- Fit: match and score (V3) ----------

    def _pairs(self) -> list[tuple[str, str]]:
        if not self.resume:
            return []
        return [(self.resume.id, j.id) for j in self.jobs]

    def to_match(self) -> list[KeptFile]:
        """Job posts the current resume hasn't been matched against yet (and didn't fail)."""
        if not self.resume:
            return []
        done = self.matches.keys() | self.match_errors.keys()
        return [j for j in self.jobs if (self.resume.id, j.id) not in done]

    def run_matches(
        self, *, on_event: "OnEvent" = None, request_id: str | None = None
    ) -> None:
        """Match every job post that still needs it, all at once (V10). Results for resumes and
        jobs that are gone are dropped; a resume waiting on a question keeps its results."""
        from core import pipeline

        waiting = {f.id for f in (self.pending_resume,) if f}
        waiting |= {u.file.id for u in self.unsure if u.box == "resume"}
        job_ids = {j.id for j in self.jobs}
        live_resumes = waiting | ({self.resume.id} if self.resume else set())

        def live(k: tuple[str, str]) -> bool:
            return k[0] in live_resumes and k[1] in job_ids

        self.matches = {k: v for k, v in self.matches.items() if live(k)}
        self.match_errors = {k: v for k, v in self.match_errors.items() if live(k)}
        if self.to_match():
            with usage.action("match", self.session_id, request_id) as used:  # V12: one line
                models = pipeline.models_for(self)
                asyncio.run(pipeline.match_missing(self, models, on_event=on_event))
                log_action(
                    request_id=used.request_id,
                    session_id=used.session_id,
                    action="match",
                    model_calls=used.calls,
                    input_tokens=used.input_tokens,
                    output_tokens=used.output_tokens,
                    cost_usd=used.cost_usd(),
                    seconds=usage.seconds_since(used),
                )

    def retry_match(self, job_id: str) -> None:
        if self.resume:
            self.match_errors.pop((self.resume.id, job_id), None)

    def fit(self, today: date) -> list["Fit"]:
        """One row per job post: its score card, or why it has none. Best score first."""
        rows = []
        for job in self.jobs:
            pair = (self.resume.id, job.id) if self.resume else None
            found = self.matches.get(pair) if pair else None
            card = None
            if found is not None and self.resume and isinstance(job.form, JobForm):
                jobs = self.resume.form.jobs if isinstance(self.resume.form, ResumeForm) else []
                card = score(found, job.form.years_needed, jobs, today)
            error = self.match_errors.get(pair) if pair else None
            rows.append(Fit(job=job, matches=found or [], card=card, error=error))
        return sorted(rows, key=lambda r: -(r.card.total if r.card else -1))


@dataclass(frozen=True)
class Fit:
    job: KeptFile
    matches: list[SkillMatch]
    card: ScoreCard | None
    error: str | None


def _norm(label: str) -> str:
    return re.sub(r"\s+", " ", label).strip().casefold()
