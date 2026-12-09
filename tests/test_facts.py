"""find_facts and the code-built lists and tables. No GPT."""

from datetime import date

import pytest

from core.facts import (
    NEED_JOB,
    NEED_RESUME,
    NOT_MATCHED,
    REMOVED,
    WHICH_JOB,
    build_table,
    find_facts,
    job_label,
    no_such_job,
    removed_note,
)
from core.facts import (
    WHICH_JOB as WHICH,
)
from core.forms import FACTS_END, FACTS_START, START
from core.models import JobEntry, JobForm, ResumeForm, SkillMatch
from core.upload import KeptFile, Uploads

TODAY = date(2026, 12, 8)
RESUME_TEXT = "Jane Doe\nBuilt APIs in Python at Acme, 2020-01 to present."


def resume() -> KeptFile:
    form = ResumeForm(
        document_type="resume",
        type_reason="r",
        skills=["Python", "SQL"],
        jobs=[JobEntry(title="Dev", company="Acme", start="2020-01", end="present", summary="s")],
        projects=[],
        education=["B.Sc"],
    )
    return KeptFile("cv.txt", "cv", RESUME_TEXT, form)


def job(i: int, must: list[str], nice: list[str] | None = None, years: int | None = 3):
    form = JobForm(
        document_type="job_post",
        type_reason="j",
        title=f"Role {i}",
        company=f"Co {i}",
        must_have=must,
        nice_to_have=nice or [],
        years_needed=years,
        duties=["d"],
    )
    return KeptFile(f"job{i}.txt", f"j{i}", f"job {i} text", form)


def m(skill, verdict, kind="must"):
    return SkillMatch(
        skill=skill, kind=kind, verdict=verdict, proof="p" if verdict != "no" else None
    )


def uploads(*jobs: KeptFile, with_resume: bool = True) -> Uploads:
    """Uploads holding these jobs, kept the way the app keeps them (so each gets its label)."""
    u = Uploads(resume=resume() if with_resume else None)
    for j in jobs:
        u._add_job(j)
    return u


@pytest.fixture
def up() -> Uploads:
    """Job 1 is a weak fit, job 2 a strong one, so score order ≠ upload order."""
    u = uploads(job(1, ["Rust", "Go"]), job(2, ["Python", "SQL"], ["AWS"]))
    u.matches[("cv", "j1")] = [m("Rust", "no"), m("Go", "partly")]
    u.matches[("cv", "j2")] = [m("Python", "yes"), m("SQL", "partly"), m("AWS", "no", "nice")]
    return u


def test_jobs_are_named_by_title_and_company(up):
    assert [job_label(j) for j in up.jobs] == ["Role 1 at Co 1", "Role 2 at Co 2"]
    # the score cards are best first; the names stay with their jobs
    assert [r.job.id for r in up.fit(TODAY)] == ["j2", "j1"]


def test_skill_gaps_lists_exactly_the_no_and_partly_skills(up):
    facts = find_facts("skill_gaps", "j2", up, TODAY)
    assert facts.message is None
    assert facts.missing == ["AWS"]
    assert facts.partly == ["SQL"]
    saved = up.matches[("cv", "j2")]
    assert set(facts.missing) | set(facts.partly) == {
        x.skill for x in saved if x.verdict in ("no", "partly")
    }


def test_skill_gaps_facts_hold_the_match_results_and_card(up):
    facts = find_facts("skill_gaps", "j1", up, TODAY)
    assert facts.text.startswith(FACTS_START) and FACTS_END in facts.text
    assert 'JOB FORM FOR "Role 1 at Co 1"' in facts.text
    assert 'MATCH RESULTS FOR "Role 1 at Co 1"' in facts.text
    assert "- Rust (must-have): no" in facts.text
    assert 'SCORE CARD FOR "Role 1 at Co 1"' in facts.text
    assert START not in facts.text  # gaps don't need the resume text


def test_compare_table_scores_match_the_cards(up):
    table = build_table(up, TODAY)
    cards = {job_label(r.job): r.card for r in up.fit(TODAY)}
    assert [row["Job"] for row in table] == ["Role 2 at Co 2", "Role 1 at Co 1"]
    for row in table:
        card = cards[row["Job"]]
        assert row["Fit score"] == card.total
        assert row["Must-have (/60)"] == card.must
        assert row["Nice-to-have (/20)"] == card.nice
        assert row["Years (/20)"] == card.years_points


def test_compare_facts_carry_the_table(up):
    facts = find_facts("compare_jobs", None, up, TODAY)
    assert facts.table == build_table(up, TODAY)
    assert "ALL JOBS, BEST FIT FIRST" in facts.text


def test_experience_has_resume_form_text_and_years(up):
    facts = find_facts("experience", None, up, TODAY)
    assert "RESUME FORM" in facts.text
    assert "YEARS OF EXPERIENCE (worked out by the app): 7" in facts.text  # Jan 2020–Dec 2026
    assert RESUME_TEXT in facts.text and START in facts.text


def test_interview_prep_has_job_and_resume(up):
    facts = find_facts("interview_prep", "j2", up, TODAY)
    assert 'JOB FORM FOR "Role 2 at Co 2"' in facts.text and RESUME_TEXT in facts.text


def test_no_such_job_names_what_was_asked():
    assert no_such_job("Job #7", 2) == (
        "There's no job post called \"Job #7\". You have 2 job posts."
    )
    assert "haven't added any" in no_such_job("Google", 0)


def test_a_picked_job_that_is_gone_asks_which(up):
    assert find_facts("skill_gaps", "gone", up, TODAY).message == WHICH


def test_gaps_with_several_jobs_and_none_picked_asks_which(up):
    assert find_facts("skill_gaps", None, up, TODAY).message == WHICH_JOB


def test_only_one_job_is_used_without_a_number():
    u = uploads(job(1, ["Python"]))
    u.matches[("cv", "j1")] = [m("Python", "no")]
    facts = find_facts("skill_gaps", None, u, TODAY)
    assert facts.job_id == "j1" and facts.missing == ["Python"]
    assert facts.job_label == "Role 1 at Co 1"


@pytest.mark.parametrize("kind", ["skill_gaps", "experience", "compare_jobs"])
def test_missing_resume_is_named(kind):
    u = uploads(job(1, ["Python"]), with_resume=False)
    assert find_facts(kind, "j1", u, TODAY).message == NEED_RESUME[kind]


@pytest.mark.parametrize("kind", ["skill_gaps", "interview_prep", "compare_jobs"])
def test_missing_job_is_named(kind):
    u = Uploads(resume=resume())
    assert find_facts(kind, None, u, TODAY).message == NEED_JOB[kind]


def test_resume_only_experience_works():
    facts = find_facts("experience", None, Uploads(resume=resume()), TODAY)
    assert facts.message is None and RESUME_TEXT in facts.text


def test_job_only_interview_prep_works_without_resume():
    u = uploads(job(1, ["Python"]), with_resume=False)
    facts = find_facts("interview_prep", None, u, TODAY)
    assert facts.message is None
    assert 'JOB FORM FOR "Role 1 at Co 1"' in facts.text and START not in facts.text
    assert not facts.has_resume


def test_unmatched_job_says_so(up):
    del up.matches[("cv", "j1")]
    up.match_errors[("cv", "j1")] = "Couldn't match this job. Try again."
    got = find_facts("skill_gaps", "j1", up, TODAY).message
    assert got == NOT_MATCHED.format(label="Role 1 at Co 1")
    rows = {r["Job"]: r for r in build_table(up, TODAY)}
    assert rows["Role 1 at Co 1"]["Fit score"] is None


def test_find_facts_calls_no_gpt(up):
    class Boom:
        def match_job(self, *a):
            raise AssertionError("find_facts must not match")

    up.matcher = Boom()
    for kind in ("skill_gaps", "experience", "interview_prep", "compare_jobs"):
        find_facts(kind, "j2", up, TODAY)


def test_removed_jobs_get_a_note_for_the_models(up):
    assert removed_note(up) == ""
    up.remove_job("j1")
    assert removed_note(up) == "These job posts were removed; do not use them: Role 1 at Co 1."
    assert REMOVED.format(label="Role 1 at Co 1") == (
        "That job post (Role 1 at Co 1) was removed, so I can't answer about it."
    )
