import pytest

from core.doc_type import decide, word_check, word_says_wrong_box

RESUME = """Jane Doe
Bengaluru | jane.doe@example.com | +91 98765 43210 | linkedin.com/in/janedoe

SUMMARY
Data analyst with 5+ years of experience in SQL and Python.

WORK EXPERIENCE
Senior Data Analyst, Acme Ltd                     Jan 2022 – Present
Data Analyst, Beta Corp                           Jun 2019 – Dec 2021
Intern, Gamma Labs                                2018 - 2019

EDUCATION
B.Tech Computer Science, 2014 – 2018

PROJECTS
Sales dashboard in Power BI

CERTIFICATIONS
AWS Cloud Practitioner
"""

JOB_POST = """Software Engineer – Bengaluru
About the role
We are looking for a backend engineer to join our team.
You will build APIs and own services end to end.

Responsibilities
- Design and ship features

Requirements
- Minimum 3 years of experience with Python
- Experience with SQL

Qualifications
B.E./B.Tech in Computer Science

Benefits
Health insurance, flexible hours. Salary: competitive.
How to apply: send your CV to careers@example.com
"""


def test_resume_is_resume():
    clues = word_check(RESUME)
    assert clues.verdict == "resume", clues


def test_job_post_is_job_post():
    clues = word_check(JOB_POST)
    assert clues.verdict == "job_post", clues


def test_ignores_capitals():
    assert word_check(RESUME.lower()).verdict == "resume"
    assert word_check(JOB_POST.upper()).verdict == "job_post"


def test_resume_saying_years_of_experience_is_not_a_job_clue():
    assert "years required" not in word_check(RESUME).job_post


def test_resume_without_headings_or_contacts_is_unclear_not_job_post():
    # The word check may miss this; the GPT check in V2 is there to catch it.
    text = "Worked at Acme on data pipelines, 2019 - 2022. Then at Beta, 2022 - present."
    assert word_check(text).verdict == "unclear"


def test_recipe_is_unclear():
    text = "Banana bread\nIngredients\n3 bananas, 2 cups flour\nMethod\nBake for 60 minutes."
    assert word_check(text).verdict == "unclear"


def test_contact_lower_down_does_not_count_as_near_the_top():
    filler = "\n".join(f"line {i}" for i in range(20))
    clues = word_check(filler + "\nEmail us at hr@example.com")
    assert "email near the top" not in clues.resume


# ---------- Word check + GPT together ----------


@pytest.mark.parametrize(
    "box,word,gpt,outcome",
    [
        # resume box
        ("resume", "resume", "resume", "keep"),
        ("resume", "resume", "job_post", "ask"),
        ("resume", "resume", "other", "ask"),
        ("resume", "unclear", "resume", "keep"),
        ("resume", "unclear", "job_post", "wrong_box"),
        ("resume", "unclear", "other", "neither"),
        # job posts box (the mirror)
        ("jobs", "job_post", "job_post", "keep"),
        ("jobs", "job_post", "resume", "ask"),
        ("jobs", "job_post", "other", "ask"),
        ("jobs", "unclear", "job_post", "keep"),
        ("jobs", "unclear", "resume", "wrong_box"),
        ("jobs", "unclear", "other", "neither"),
    ],
)
def test_decide(box, word, gpt, outcome):
    assert decide(box, word, gpt) == outcome


def test_word_check_alone_removes_wrong_box():
    assert word_says_wrong_box("resume", "job_post")
    assert word_says_wrong_box("jobs", "resume")
    assert not word_says_wrong_box("resume", "unclear")
    assert not word_says_wrong_box("jobs", "job_post")
