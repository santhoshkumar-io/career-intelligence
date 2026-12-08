import random
from datetime import date

import pytest

from core.models import JobEntry, SkillMatch
from core.score import experience, job_months, score

TODAY = date(2026, 12, 8)
NOW = (2026, 12)


def job(start: str, end: str, title: str = "Analyst") -> JobEntry:
    return JobEntry(title=title, company="Acme", start=start, end=end, summary="Work.")


def m(skill: str, verdict: str, kind: str = "must") -> SkillMatch:
    return SkillMatch(
        skill=skill, kind=kind, verdict=verdict, proof="x" if verdict != "no" else None
    )


# ---------- Dates ----------


def test_one_job_counts_both_ends():
    assert len(job_months(job("2020-01", "2020-03"), NOW)) == 3
    assert len(job_months(job("2019-06", "2021-05"), NOW)) == 24


def test_present_is_today():
    assert len(job_months(job("2026-01", "present"), NOW)) == 12


def test_overlapping_jobs_count_once():
    years, _ = experience([job("2020-01", "2021-12"), job("2021-01", "2022-12")], TODAY)
    assert years == 3.0  # 2020, 2021, 2022: 36 months, not 48


def test_job_inside_another_adds_nothing():
    years, _ = experience([job("2018-01", "2021-12"), job("2019-03", "2019-08")], TODAY)
    assert years == 4.0


def test_gap_between_jobs_is_not_counted():
    years, _ = experience([job("2018-01", "2018-12"), job("2020-01", "2020-12")], TODAY)
    assert years == 2.0


def test_year_only_counts_mid_year():
    assert len(job_months(job("2018", "2019"), NOW)) == 12  # Jul 2018 – Jun 2019
    _, notes = experience([job("2018", "2019")], TODAY)
    assert any("mid-year" in n for n in notes)


@pytest.mark.parametrize(
    "start,end,months",
    [("2018", "2018", 6), ("2018-09", "2018", 4), ("2018", "2018-03", 3)],
)
def test_year_only_in_the_same_year(start, end, months):
    assert len(job_months(job(start, end), NOW)) == months


def test_start_after_end_counts_zero_with_a_note():
    years, notes = experience([job("2022-05", "2021-01", title="Odd job")], TODAY)
    assert years == 0
    assert notes == ["Odd job: the start date is after the end date, so it wasn't counted."]


def test_no_jobs_is_zero_years():
    assert experience([], TODAY) == (0, [])


# ---------- Score ----------


def test_the_weights():
    matches = [
        m("Python", "yes"),
        m("SQL", "partly"),
        m("AWS", "yes", "nice"),
        m("Go", "no", "nice"),
    ]
    card = score(matches, years_needed=4, jobs=[job("2022-01", "2023-12")], today=TODAY)
    assert card.must == 45.0  # 60 × (1 + 0.5) / 2
    assert card.nice == 10.0  # 20 × 1 / 2
    assert card.years_points == 10.0  # 20 × 2 / 4
    assert card.total == 65.0
    assert card.missing == ["Go"] and card.partly == ["SQL"]


def test_full_points_when_nothing_is_asked():
    card = score([m("Python", "no")], years_needed=None, jobs=[], today=TODAY)
    assert card.nice == 20 and card.years_points == 20 and card.must == 0
    assert score([], years_needed=0, jobs=[], today=TODAY).total == 100


def test_no_must_haves_is_full_marks_with_a_note():
    card = score([m("AWS", "no", "nice")], years_needed=None, jobs=[], today=TODAY)
    assert card.must == 60 and card.nice == 0
    assert any("no must-have" in n for n in card.notes)


def test_years_are_capped():
    card = score([], years_needed=2, jobs=[job("2010-01", "present")], today=TODAY)
    assert card.years_points == 20


def test_missing_lists_must_haves_first():
    matches = [m("AWS", "no", "nice"), m("Python", "no"), m("SQL", "yes")]
    assert score(matches, None, [], TODAY).missing == ["Python", "AWS"]


def test_same_inputs_same_card():
    matches = [m("Python", "yes"), m("SQL", "partly"), m("AWS", "no", "nice")]
    jobs = [job("2019-06", "present"), job("2018", "2019")]
    first = score(matches, 5, jobs, TODAY)
    assert all(score(matches, 5, jobs, TODAY) == first for _ in range(20))


def test_breakdown_always_adds_up_to_the_total():
    rng = random.Random(7)
    for _ in range(2000):
        matches = [
            m(f"s{i}", rng.choice(["yes", "partly", "no"]), rng.choice(["must", "nice"]))
            for i in range(rng.randint(0, 9))
        ]
        start = f"{rng.randint(2005, 2024)}-{rng.randint(1, 12):02d}"
        card = score(matches, rng.choice([None, 0, 1, 3, 7]), [job(start, "present")], TODAY)
        shown = [f"{x:.1f}" for x in (card.must, card.nice, card.years_points)]
        assert f"{sum(float(s) for s in shown):.1f}" == f"{card.total:.1f}"
        assert 0 <= card.total <= 100
