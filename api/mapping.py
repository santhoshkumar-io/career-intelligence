"""core/ objects → the API's shapes, in one place. No business logic: every value comes from
core/ as it is (scores from core.score, labels and messages from core.upload)."""

from datetime import date

from api import schemas as s
from core import limits, score
from core.pipeline import Progress, Report
from core.upload import (
    ALLOWED_TYPES,
    MAX_FILE_MB,
    MAX_JOB_POSTS,
    MAX_WORDS,
    Fit,
    KeptFile,
    Uploads,
)

MAX_QUESTION_CHARS = 2000  # V16: a longer question gets 422


def kept_file(f: KeptFile) -> s.KeptFile:
    return s.KeptFile(
        id=f.id, name=f.name, words=len(f.text.split()), label=f.label or None, form=f.form
    )


def score_card(card: score.ScoreCard) -> s.ScoreCard:
    return s.ScoreCard(
        total=card.total,
        must=card.must,
        nice=card.nice,
        years_points=card.years_points,
        must_points=score.MUST_POINTS,
        nice_points=score.NICE_POINTS,
        years_points_max=score.YEARS_POINTS,
        your_years=card.your_years,
        years_needed=card.years_needed,
        missing=list(card.missing),
        partly=list(card.partly),
        not_checked=list(card.not_checked),
        notes=list(card.notes),
    )


def fit_row(row: Fit) -> s.FitRow:
    return s.FitRow(
        job_id=row.job.id,
        label=row.job.label or row.job.name,
        card=score_card(row.card) if row.card else None,
        matches=list(row.matches),
        error=row.error,
    )


def left(limiter: limits.Limiter, ip: str) -> int:
    return max(0, limiter.limit - limiter.used(ip))


def state(up: Uploads, ip: str, today: date) -> s.AppState:
    return s.AppState(
        resume=kept_file(up.resume) if up.resume else None,
        pending_resume=kept_file(up.pending_resume) if up.pending_resume else None,
        jobs=[kept_file(j) for j in up.jobs],
        unsure=[
            s.UnsureFile(
                file=kept_file(u.file),
                box=u.box,
                question=u.question,
                reason=u.file.form.type_reason if u.file.form else "",
            )
            for u in up.unsure
        ],
        failed=[
            s.FailedFile(file_id=f.upload.id, name=f.upload.name, box=f.box, message=f.message)
            for f in up.failed
        ],
        fit=[fit_row(r) for r in up.fit(today)] if up.resume and up.jobs else [],
        removed_jobs=[s.RemovedJob(job_id=r.id, label=r.label) for r in up.removed],
        limits=s.Limits(
            uploads_left=left(limits.uploads, ip),
            uploads_per_hour=limits.uploads.limit,
            questions_left=left(limits.questions, ip),
            questions_per_hour=limits.questions.limit,
        ),
        constants=CONSTANTS,
    )


def report(r: Report) -> s.UploadReport:
    return s.UploadReport(resume=list(r.resume), errors=list(r.errors), skipped=list(r.skipped))


def progress(p: Progress) -> s.ProgressEvent:
    return s.ProgressEvent(
        file_id=p.file_id, name=p.name, box=p.box, stage=p.stage, message=p.message
    )


CONSTANTS = s.Constants(
    max_job_posts=MAX_JOB_POSTS,
    max_file_mb=MAX_FILE_MB,
    allowed_types=list(ALLOWED_TYPES),
    max_words_resume=MAX_WORDS["resume"],
    max_words_job=MAX_WORDS["jobs"],
    max_question_chars=MAX_QUESTION_CHARS,
    must_points=score.MUST_POINTS,
    nice_points=score.NICE_POINTS,
    years_points=score.YEARS_POINTS,
)
