"""Upload rules: which files the app takes, and what it keeps for the session.

No Streamlit here. The screen hands files in and shows the messages that come back.
"""

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

from core.doc_type import word_check
from core.read import read_file

ALLOWED_TYPES = ("pdf", "txt")
MAX_FILE_MB = 5
MAX_FILE_BYTES = MAX_FILE_MB * 1024 * 1024
MAX_JOB_POSTS = 5


def check_file(name: str, size: int) -> str | None:
    """Return an error message for a file the app won't take, or None if it's fine."""
    if Path(name).suffix.lower().lstrip(".") not in ALLOWED_TYPES:
        return f"{name}: only PDF or .txt files"
    if size > MAX_FILE_BYTES:
        return f"{name}: must be under {MAX_FILE_MB} MB"
    if size == 0:
        return f"{name}: the file is empty"
    return None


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


@dataclass(frozen=True)
class KeptFile:
    """A file the app has read and kept."""

    name: str
    id: str
    text: str


def _read(upload: Upload) -> KeptFile | str:
    """Check and read one file. Returns the kept file, or an error message."""
    error = check_file(upload.name, len(upload.data))
    if error:
        return error
    result = read_file(upload.name, upload.data)
    if not result.ok:
        return f"{upload.name}: {result.error}"
    return KeptFile(upload.name, upload.id, result.text)


@dataclass(frozen=True)
class JobResult:
    blocked: str | None = None  # set → nothing in the batch was read or kept
    errors: list[str] = field(default_factory=list)  # files that couldn't be read
    skipped: list[str] = field(default_factory=list)  # copies and resumes, left out


@dataclass
class Uploads:
    """Everything uploaded this session: one resume and up to 5 job posts."""

    resume: KeptFile | None = None
    pending_resume: KeptFile | None = None  # waiting on "Replace your current resume?"
    jobs: list[KeptFile] = field(default_factory=list)

    # ---------- Resume box ----------

    def offer_resume(self, upload: Upload) -> str | None:
        """Take a file from the resume box. Returns an error message, or None."""
        uid = upload.id
        if any(f and f.id == uid for f in (self.resume, self.pending_resume)):
            return None  # already have it
        for job in self.jobs:
            if job.id == uid:
                return f"{upload.name} is already one of your job posts."
        kept = _read(upload)
        if isinstance(kept, str):
            return kept
        if word_check(kept.text).verdict == "job_post":
            return (
                f"{upload.name} looks like a job post, not a resume, so it was removed. "
                "Put job posts in the job posts box."
            )
        self._take_resume(kept)
        return None

    def _take_resume(self, kept: KeptFile) -> None:
        if self.resume is None:
            self.resume = kept
        else:
            self.pending_resume = kept  # the screen asks "Replace your current resume?"

    def replace_resume(self) -> None:
        if self.pending_resume:
            self.resume, self.pending_resume = self.pending_resume, None

    def keep_current_resume(self) -> None:
        self.pending_resume = None

    def remove_resume(self) -> None:
        self.resume = self.pending_resume = None

    # ---------- Job posts box ----------

    def offer_jobs(self, uploads: list[Upload]) -> JobResult:
        """Take a batch from the job posts box. Too many → the whole batch is refused unread."""
        blocked = check_job_count(len(self.jobs), len(uploads))
        if blocked:
            return JobResult(blocked=blocked)

        errors: list[str] = []
        skipped: list[str] = []
        for upload in uploads:
            uid = upload.id
            same_job = next((j.name for j in self.jobs if j.id == uid), None)
            if self.resume and uid == self.resume.id:
                skipped.append(f"{upload.name} is the same file as your resume, so it was removed.")
                continue
            if same_job:
                skipped.append(f"{upload.name} is the same file as {same_job}, so it was removed.")
                continue
            kept = _read(upload)
            if isinstance(kept, str):
                errors.append(kept)
                continue
            if word_check(kept.text).verdict == "resume":
                skipped.append(
                    f"{upload.name} looks like a resume, not a job post, so it was removed. "
                    "Put your resume in the resume box."
                )
                continue
            self.jobs.append(kept)
        return JobResult(errors=errors, skipped=skipped)

    def remove_job(self, job_id: str) -> None:
        self.jobs = [j for j in self.jobs if j.id != job_id]
