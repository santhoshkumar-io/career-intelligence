"""Upload rules: which files the app takes, and what it keeps for the session.

No Streamlit here. The screen hands files in and shows the messages that come back.
Each kept file is checked twice for its type (word check, then GPT) and gets a filled form.
"""

import hashlib
import re
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any, Literal

from core import forms, match
from core.doc_type import Box, decide, word_check, word_says_wrong_box
from core.forms import FormError
from core.models import JobForm, ResumeForm, SkillMatch
from core.read import read_file
from core.score import ScoreCard, score
from core.session import new_id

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


Step = tuple[Literal["error", "removed", "keep", "ask"], Any]


@dataclass
class Uploads:
    """Everything uploaded this session: one resume and up to 5 job posts.

    `filler` fills the forms (core.forms) and `matcher` matches skills (core.match).
    Tests swap in fakes for both.
    """

    resume: KeptFile | None = None
    session_id: str = field(default_factory=new_id)  # the tab that owns these files (V9)
    pending_resume: KeptFile | None = None  # waiting on "Replace your current resume?"
    jobs: list[KeptFile] = field(default_factory=list)
    unsure: list[Unsure] = field(default_factory=list)  # waiting on QUESTION[box]
    filler: Any = forms
    matcher: Any = match
    # Saved match results, per (resume id, job id). Scores are worked out from these, so the
    # same saved results always give the same score and re-scoring never calls GPT.
    matches: dict[tuple[str, str], list[SkillMatch]] = field(default_factory=dict)
    match_errors: dict[tuple[str, str], str] = field(default_factory=dict)
    removed: list[Removed] = field(default_factory=list)  # job posts removed this session (V9)
    # Files that failed on our side (OpenAI down, timeout, server error) since the screen last
    # looked. Their upload slots are given back (V9, decision 0009).
    our_failures: int = 0

    def _all_ids(self) -> dict[str, str]:
        """id → what to call it in a "same file as" message."""
        ids = {j.id: j.name for j in self.jobs}
        ids |= {u.file.id: u.file.name for u in self.unsure}
        for f in (self.resume, self.pending_resume):
            if f:
                ids[f.id] = "your resume"
        return ids

    def _process(self, box: Box, upload: Upload) -> Step:
        """Read, word check, fill the form with GPT, then decide what to do with the file."""
        error = check_file(upload.name, len(upload.data)) or check_real_type(
            upload.name, upload.data
        )
        if error:
            return "error", error
        result = read_file(upload.name, upload.data)
        if not result.ok:
            return "error", f"{upload.name}: {result.error}"
        too_long = check_words(box, upload.name, result.text)
        if too_long:
            return "error", too_long  # before any model call
        word = word_check(result.text).verdict
        if word_says_wrong_box(box, word):
            return "removed", wrong_box_message(box, upload.name)  # no GPT call needed
        fill = self.filler.fill_resume if box == "resume" else self.filler.fill_job
        try:
            form = fill(result.text)
        except FormError as e:
            if e.ours:
                self.our_failures += 1
            return "error", f"{upload.name}: {e}"
        kept = KeptFile(upload.name, upload.id, result.text, form)
        outcome = decide(box, word, form.document_type)
        if outcome == "wrong_box":
            return "removed", wrong_box_message(box, upload.name)
        if outcome == "neither":
            return "removed", neither_message(upload.name)
        return outcome, kept

    # ---------- Resume box ----------

    def offer_resume(self, upload: Upload) -> str | None:
        """Take a file from the resume box. Returns a message for the user, or None."""
        same = self._all_ids().get(upload.id)
        if same == "your resume":
            return None  # already have it
        if same:
            return f"{upload.name} is the same file as {same}."
        kind, value = self._process("resume", upload)
        if kind in ("error", "removed"):
            return value
        if kind == "ask":
            self.unsure.append(Unsure("resume", value))
        else:
            self._take_resume(value)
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

    def job_slots_used(self) -> int:
        return len(self.jobs) + sum(u.box == "jobs" for u in self.unsure)

    def offer_jobs(self, uploads: list[Upload]) -> JobResult:
        """Take a batch from the job posts box. Too many → the whole batch is refused unread."""
        blocked = check_job_count(self.job_slots_used(), len(uploads))
        if blocked:
            return JobResult(blocked=blocked)

        errors: list[str] = []
        skipped: list[str] = []
        for upload in uploads:
            same = self._all_ids().get(upload.id)
            if same:
                skipped.append(f"{upload.name} is the same file as {same}, so it was removed.")
                continue
            kind, value = self._process("jobs", upload)
            if kind == "error":
                errors.append(value)
            elif kind == "removed":
                skipped.append(value)
            elif kind == "ask":
                self.unsure.append(Unsure("jobs", value))
            else:
                self._add_job(value)
        return JobResult(errors=errors, skipped=skipped)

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
        self._pop_unsure(file_id)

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

    def run_matches(self) -> None:
        """Match every job post that needs it: one GPT call each. Old results are dropped."""
        live = set(self._pairs())
        self.matches = {k: v for k, v in self.matches.items() if k in live}
        self.match_errors = {k: v for k, v in self.match_errors.items() if k in live}
        for job in self.to_match():
            pair = (self.resume.id, job.id)
            try:
                self.matches[pair] = self.matcher.match_job(self.resume.text, job.form)
            except FormError as e:
                self.match_errors[pair] = str(e)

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
