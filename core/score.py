"""Years of experience and the fit score. Plain Python: no GPT, no files, no clock.

Every number the app shows as a score or a year count comes from here (decision 0003).
Weights and date rules are in the Reference section of docs/product-plan.md.
"""

from dataclasses import dataclass, field
from datetime import date

from core.models import JobEntry, SkillMatch

# ---------- Weights (the only place they live) ----------

MUST_POINTS = 60
NICE_POINTS = 20
YEARS_POINTS = 20
PARTLY = 0.5  # a "partly" counts as half a "yes"

# A year with no month: a start counts from July, an end up to June ("mid-year").
YEAR_ONLY_START_MONTH = 7
YEAR_ONLY_END_MONTH = 6

Month = tuple[int, int]  # (year, month)


# ---------- Years of experience ----------


def _parse(value: str, is_end: bool, today: Month) -> tuple[Month, bool]:
    """Returns ((year, month), year_only)."""
    if value == "present":
        return today, False
    if len(value) == 4:
        return (int(value), YEAR_ONLY_END_MONTH if is_end else YEAR_ONLY_START_MONTH), True
    year, month = value.split("-")
    return (int(year), int(month)), False


def job_months(job: JobEntry, today: Month) -> set[Month]:
    """Every calendar month this job covers, both ends included.

    A year alone means mid-year. When start and end fall in the same year and mid-year
    would put the end before the start, the year is filled out instead:
    - "2018 – 2018" → Apr to Sep 2018 (6 months)
    - "2018-09 – 2018" → Sep to Dec 2018
    - "2018 – 2018-03" → Jan to Mar 2018
    """
    start, start_year_only = _parse(job.start, False, today)
    end, end_year_only = _parse(job.end, True, today)
    if start > end and start[0] == end[0]:
        if start_year_only and end_year_only:
            start, end = (start[0], 4), (end[0], 9)
        elif end_year_only:
            end = (end[0], 12)
        elif start_year_only:
            start = (start[0], 1)
    months: set[Month] = set()
    y, m = start
    while (y, m) <= end:
        months.add((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def experience(jobs: list[JobEntry], today: date) -> tuple[float, list[str]]:
    """Total years across all jobs, overlapping months counted once. Also returns notes."""
    now: Month = (today.year, today.month)
    covered: set[Month] = set()
    notes: list[str] = []
    for job in jobs:
        months = job_months(job, now)
        if not months:
            name = job.title or job.company or "A job"
            notes.append(f"{name}: the start date is after the end date, so it wasn't counted.")
        covered |= months
    if any(len(v) == 4 for j in jobs for v in (j.start, j.end)):
        notes.append("Some dates have a year but no month; those count from mid-year.")
    return len(covered) / 12, notes


# ---------- The score ----------


@dataclass(frozen=True)
class ScoreCard:
    must: float  # out of MUST_POINTS
    nice: float  # out of NICE_POINTS
    years_points: float  # out of YEARS_POINTS
    total: float  # always must + nice + years_points, as shown
    your_years: float
    years_needed: int | None
    missing: list[str] = field(default_factory=list)  # "no" skills, must-haves first
    partly: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    # Skills counted as no because their proof line wasn't found in the resume (V5).
    not_checked: list[str] = field(default_factory=list)


def _share(matches: list[SkillMatch]) -> float:
    """(yes + 0.5 × partly) / count."""
    got = sum(1 if m.verdict == "yes" else PARTLY if m.verdict == "partly" else 0 for m in matches)
    return got / len(matches)


def _tenths(x: float) -> int:
    return round(x * 10)


def score(
    matches: list[SkillMatch], years_needed: int | None, jobs: list[JobEntry], today: date
) -> ScoreCard:
    must = [m for m in matches if m.kind == "must"]
    nice = [m for m in matches if m.kind == "nice"]
    your_years, notes = experience(jobs, today)

    if must:
        must_pts = MUST_POINTS * _share(must)
    else:
        must_pts = MUST_POINTS
        notes = [*notes, "The job post lists no must-have skills, so that part is full marks."]
    nice_pts = NICE_POINTS * _share(nice) if nice else NICE_POINTS
    if years_needed:
        years_pts = YEARS_POINTS * min(1.0, your_years / years_needed)
    else:
        years_pts = YEARS_POINTS

    # Round each part, then add the rounded parts, so the breakdown always adds up to the total.
    parts = [_tenths(must_pts), _tenths(nice_pts), _tenths(years_pts)]
    return ScoreCard(
        must=parts[0] / 10,
        nice=parts[1] / 10,
        years_points=parts[2] / 10,
        total=sum(parts) / 10,
        your_years=round(your_years, 1),
        years_needed=years_needed,
        missing=[m.skill for m in must + nice if m.verdict == "no"],
        partly=[m.skill for m in must + nice if m.verdict == "partly"],
        notes=notes,
        not_checked=[m.skill for m in must + nice if m.not_checked],
    )
