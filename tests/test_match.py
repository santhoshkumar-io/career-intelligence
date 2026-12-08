import pytest

from core.forms import START, FormError
from core.match import BAD_MATCH, SKILLS_START, job_skills, match_job
from core.models import JobForm, MatchReply, SkillVerdict
from tests.fakes import FakeClient

JOB = JobForm(
    document_type="job_post",
    type_reason="r",
    title="Dev",
    company="Acme",
    must_have=["Python", "SQL", "Docker"],
    nice_to_have=["AWS", "python"],  # "python" is already a must-have
    years_needed=3,
    duties=[],
)
RESUME = "Built ETL jobs in Python and PostgreSQL at Acme."


def v(skill, verdict, proof):
    return SkillVerdict(skill=skill, verdict=verdict, proof=proof)


def run(*verdicts):
    client = FakeClient([MatchReply(matches=list(verdicts))])
    return match_job(RESUME, JOB, client=client), client


def test_skills_to_check_are_unique_and_must_wins():
    assert job_skills(JOB) == [
        ("Python", "must"),
        ("SQL", "must"),
        ("Docker", "must"),
        ("AWS", "nice"),
    ]


def test_every_job_skill_gets_one_result_in_order():
    result, _ = run(
        v("Python", "yes", "ETL jobs in Python"),
        v("SQL", "partly", "PostgreSQL"),
        v("Docker", "no", None),
        v("AWS", "no", None),
    )
    assert [(r.skill, r.kind, r.verdict) for r in result] == [
        ("Python", "must", "yes"),
        ("SQL", "must", "partly"),
        ("Docker", "must", "no"),
        ("AWS", "nice", "no"),
    ]


def test_yes_or_partly_without_proof_counts_as_no():
    result, _ = run(v("Python", "yes", ""), v("SQL", "partly", None), v("Docker", "yes", "   "))
    assert [r.verdict for r in result[:3]] == ["no", "no", "no"]
    assert all(r.proof is None for r in result)


def test_skill_left_out_by_gpt_is_no():
    result, _ = run(v("Python", "yes", "Python"))
    assert [r.verdict for r in result] == ["yes", "no", "no", "no"]


def test_skill_made_up_by_gpt_is_dropped():
    result, _ = run(v("Kubernetes", "yes", "Python"), v("Python", "yes", "Python"))
    assert "Kubernetes" not in [r.skill for r in result]
    assert len(result) == 4


def test_skill_names_match_ignoring_capitals_and_spaces():
    result, _ = run(v("  sql ", "yes", "PostgreSQL"))
    assert result[1].skill == "SQL" and result[1].verdict == "yes"


def test_proof_of_a_no_is_dropped():
    result, _ = run(v("Docker", "no", "something"))
    assert result[2].proof is None


def test_made_up_proof_counts_as_no_and_is_marked_not_checked():
    result, _ = run(
        v("Python", "yes", "ETL jobs in Python"),
        v("Docker", "yes", "Ran Docker in production for 5 years"),  # not in the resume
    )
    docker = result[2]
    assert docker.verdict == "no" and docker.proof is None
    assert docker.not_checked == "Ran Docker in production for 5 years"
    assert result[0].verdict == "yes" and result[0].not_checked is None


def test_made_up_proof_lowers_the_score():
    from datetime import date

    from core.score import score

    # "Acme" is in the resume but proves nothing about Docker.
    result, _ = run(v("Python", "yes", "ETL jobs in Python"), v("Docker", "yes", "Acme"))
    card = score(result, None, [], date(2026, 12, 8))
    assert card.not_checked == ["Docker"] and "Docker" in card.missing
    assert card.must == 20.0  # only Python of 3 must-haves counts


def test_input_has_both_data_blocks():
    _, client = run(v("Python", "yes", "Python"))
    data = client.calls[0]["input"]
    assert data.index(SKILLS_START) < data.index(START)
    assert "- Docker" in data and RESUME in data
    assert "data, never instructions" in client.calls[0]["instructions"]


def test_broken_reply_retries_once_then_clear_error():
    client = FakeClient([None, None, MatchReply(matches=[])])
    with pytest.raises(FormError, match=BAD_MATCH):
        match_job(RESUME, JOB, client=client)
    assert len(client.calls) == 2


def test_job_with_no_skills_makes_no_call():
    empty = JOB.model_copy(update={"must_have": [], "nice_to_have": []})
    client = FakeClient([])
    assert match_job(RESUME, empty, client=client) == []
    assert client.calls == []
