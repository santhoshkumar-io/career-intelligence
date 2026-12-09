"""Pick the facts a chat question needs, from saved data.

No GPT: this picks from the saved forms, match results and score cards. The one search is
for experience and interview-prep questions (V7, decision 0001): instead of the whole resume
text, GPT gets the TOP pieces of the resume closest to the question (core/search.py). If the
search can't run, the whole resume text is used, as before V7.

Jobs are known by their file-hash id and shown by a fixed label, such as "Backend Engineer at
Acme" (V9, decision 0011). A label never changes while its job is kept, so an answer about a job
still points at that job after another one is removed.
"""

import json
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from core import search
from core.forms import FACTS_END, FACTS_START, wrap
from core.models import JobForm, QuestionType, ResumeForm
from core.score import MUST_POINTS, NICE_POINTS, YEARS_POINTS, experience
from core.upload import Fit, KeptFile, Uploads

# Fixed replies when something the question needs isn't there.
NEED_RESUME = {
    "skill_gaps": "Add your resume to see which skills you're missing.",
    "experience": "Add your resume to ask about your experience.",
    "compare_jobs": "Add your resume to compare your fit across jobs.",
}
NEED_JOB = {
    "skill_gaps": "Add a job post to ask about skill gaps.",
    "interview_prep": "Add a job post to prepare for its interview.",
    "compare_jobs": "Add a job post to compare your fit.",
}
WHICH_JOB = "Which job? Pick one in the job list above the chat, or name it in your question."
NOT_MATCHED = "{label} hasn't been matched yet. Press Retry on its score card, then ask again."
REMOVED = "That job post ({label}) was removed, so I can't answer about it."


@dataclass
class Facts:
    """What find_facts returns. If `message` is set, the app shows it and asks GPT nothing."""

    question_type: QuestionType
    job_id: str | None = None
    job_label: str | None = None
    message: str | None = None
    text: str = ""  # the facts for GPT, already in their data markers
    has_resume: bool = False
    resume_text: str = ""  # what proof lines are checked against (V5), always the whole text
    pieces: list[str] = field(default_factory=list)  # labels of the resume pieces sent (V7)
    search_fallback: bool = False  # the search failed, so the whole resume was sent (V12)
    # Built by code, shown as they are:
    missing: list[str] = field(default_factory=list)
    partly: list[str] = field(default_factory=list)
    table: list[dict[str, Any]] = field(default_factory=list)


# ---------- Job names ----------


def job_label(job: KeptFile) -> str:
    """The fixed label the screen and chat use (core/upload.py sets it when the job is kept)."""
    return job.label or job.name


def no_such_job(name: str, count: int) -> str:
    if count == 0:
        return f'There\'s no job post called "{name}". You haven\'t added any job posts yet.'
    posts = "1 job post" if count == 1 else f"{count} job posts"
    return f'There\'s no job post called "{name}". You have {posts}.'


def removed_note(uploads: Uploads) -> str:
    """The line put first in the history sent to the models when jobs have been removed."""
    if not uploads.removed:
        return ""
    names = "; ".join(r.label for r in uploads.removed)
    return f"These job posts were removed; do not use them: {names}."


# ---------- Code-built answers ----------


def _rows_by_id(uploads: Uploads, today: date) -> dict[str, Fit]:
    return {r.job.id: r for r in uploads.fit(today)}


def build_table(uploads: Uploads, today: date) -> list[dict[str, Any]]:
    """One row per job, best score first, read straight from the score cards."""
    rows = []
    for r in uploads.fit(today):
        label = job_label(r.job)
        if r.card is None:
            rows.append(
                {
                    "Job": label,
                    "Fit score": None,
                    f"Must-have (/{MUST_POINTS})": None,
                    f"Nice-to-have (/{NICE_POINTS})": None,
                    f"Years (/{YEARS_POINTS})": None,
                    "Missing": r.error or "Not matched yet",
                }
            )
            continue
        c = r.card
        rows.append(
            {
                "Job": label,
                "Fit score": c.total,
                f"Must-have (/{MUST_POINTS})": c.must,
                f"Nice-to-have (/{NICE_POINTS})": c.nice,
                f"Years (/{YEARS_POINTS})": c.years_points,
                "Missing": ", ".join(c.missing) or "nothing",
            }
        )
    return rows


# ---------- Facts as text for GPT ----------


def _resume_part(resume: KeptFile, today: date) -> str:
    form = resume.form
    if not isinstance(form, ResumeForm):
        return "RESUME FORM: not available"
    years, _ = experience(form.jobs, today)
    data = form.model_dump(exclude={"document_type", "type_reason"})
    return (
        "RESUME FORM (filled from the resume):\n"
        + json.dumps(data, ensure_ascii=False, indent=1)
        + f"\n\nYEARS OF EXPERIENCE (worked out by the app): {round(years, 1):g}"
    )


def _job_part(job: KeptFile) -> str:
    form = job.form
    data = form.model_dump(exclude={"document_type", "type_reason"}) if form else {}
    return f'JOB FORM FOR "{job_label(job)}" (filled from the job post):\n' + json.dumps(
        data, ensure_ascii=False, indent=1
    )


def _match_part(row: Fit) -> str:
    n = f'"{job_label(row.job)}"'
    lines = [f"MATCH RESULTS FOR {n} (resume vs this job's skills):"]
    for m in row.matches:
        kind = "must-have" if m.kind == "must" else "nice-to-have"
        proof = f' (proof: "{m.proof}")' if m.proof else ""
        lines.append(f"- {m.skill} ({kind}): {m.verdict}{proof}")
    c = row.card
    if c:
        needed = c.years_needed if c.years_needed else "not stated"
        lines.append(
            f"\nSCORE CARD FOR {n} (worked out by the app): total {c.total:g} / 100 = "
            f"must-have {c.must:g} / {MUST_POINTS} + nice-to-have {c.nice:g} / {NICE_POINTS} "
            f"+ years {c.years_points:g} / {YEARS_POINTS}. Your years: {c.your_years:g}; "
            f"years needed: {needed}."
        )
        lines.append("Missing: " + (", ".join(c.missing) or "nothing"))
        lines.append("Partly there: " + (", ".join(c.partly) or "nothing"))
    return "\n".join(lines)


def _table_part(table: list[dict[str, Any]]) -> str:
    lines = ["ALL JOBS, BEST FIT FIRST (worked out by the app):"]
    for row in table:
        lines.append("- " + "; ".join(f"{k}: {v}" for k, v in row.items()))
    return "\n".join(lines)


# ---------- find_facts ----------


def _query(question: str, job: KeptFile | None) -> str:
    """What to search with. For interview prep, the job's title and must-haves are added:
    "How do I prepare for this job?" alone says little about which resume pieces matter."""
    form = job.form if job else None
    if not isinstance(form, JobForm):
        return question
    return f"{question}\nJob: {job_label(job)}\nSkills: {', '.join(form.must_have)}"


def _resume_text(
    resume: KeptFile, session_id: str, query: str | None, facts: Facts
) -> tuple[str, str]:
    """(a line for the facts, the resume text block): the closest pieces if the search runs,
    otherwise the whole text."""
    if query:
        try:
            found = search.top_pieces(session_id, resume.id, resume.text, query)
        except search.SearchError:
            found = []  # e.g. OpenAI unreachable: send the whole text, as before V7
            facts.search_fallback = True
        if found:
            facts.pieces = [p.label for p in found]
            note = (
                f"RESUME TEXT: the {len(found)} parts of the resume that best match the "
                "question are below, between the document markers. Quote proof lines from "
                "them. The resume form above covers the whole resume, so if the form or these "
                "parts show what the question asks about, the resume shows it."
            )
            return note, wrap("\n\n".join(f"[{p.label}]\n{p.text}" for p in found))
    return "", wrap(resume.text)


def find_facts(
    question_type: QuestionType,
    job_id: str | None,
    uploads: Uploads,
    today: date,
    question: str | None = None,
) -> Facts:
    """The saved data a question needs, or a fixed message if something is missing.
    `job_id` is the job the question is about (the chat has already turned a label into an id);
    `question` is what the resume search uses (V7); without it the whole resume text is sent."""
    facts = Facts(
        question_type=question_type,
        has_resume=uploads.resume is not None,
        resume_text=uploads.resume.text if uploads.resume else "",
    )
    resume, jobs = uploads.resume, uploads.jobs

    job = uploads.job_by_id(job_id)
    if job_id is not None and job is None:
        facts.message = WHICH_JOB  # the picked job is gone: ask again
        return facts
    if job is None and len(jobs) == 1 and question_type != "compare_jobs":
        job = jobs[0]  # only one job: that's the one
    if job is not None:
        facts.job_id, facts.job_label = job.id, job_label(job)

    if not resume and question_type in NEED_RESUME:
        facts.message = NEED_RESUME[question_type]
        return facts
    if not jobs and question_type in NEED_JOB:
        facts.message = NEED_JOB[question_type]
        return facts

    parts: list[str] = [f"QUESTION TYPE: {question_type}"]
    if resume and question_type in ("experience", "interview_prep"):
        parts.append(_resume_part(resume, today))

    if question_type == "compare_jobs":
        facts.table = build_table(uploads, today)
        parts.append(_table_part(facts.table))
    elif question_type in ("skill_gaps", "interview_prep") and job is None:
        facts.message = WHICH_JOB
        return facts

    if job is not None and question_type != "compare_jobs":
        parts.append(_job_part(job))
        if resume:
            row = _rows_by_id(uploads, today)[job.id]
            if row.card is None:
                if question_type == "skill_gaps":
                    facts.message = NOT_MATCHED.format(label=job_label(job))
                    return facts
            else:
                parts.append(_match_part(row))
                if question_type == "skill_gaps":
                    facts.missing = list(row.card.missing)
                    facts.partly = list(row.card.partly)

    resume_block = ""
    if resume and question_type in ("experience", "interview_prep"):
        prep_job = job if question_type == "interview_prep" else None
        query = _query(question, prep_job) if question else None
        note, resume_block = _resume_text(resume, uploads.session_id, query, facts)
        if note:
            parts.append(note)
    text = wrap("\n\n".join(parts), FACTS_START, FACTS_END)
    if resume_block:
        text += "\n\n" + resume_block
    facts.text = text
    return facts
