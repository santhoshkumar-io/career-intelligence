"""The proof check (core/proof.py). No GPT."""

import pytest

from core.proof import check, is_weak, normalise

RESUME = """Ravi Kumar
SKILLS
Python, FastAPI, Docker, AWS (ECS, S3)

EXPERIENCE
Software Engineer, Lakeside Payments        Apr 2022 – Present
- Built REST APIs in Python with FastAPI, used by 40 partner banks.
- Packaged services with Docker and
  deployed them to AWS ECS.
"""


@pytest.mark.parametrize(
    "line",
    [
        "Built REST APIs in Python with FastAPI, used by 40 partner banks.",
        "built rest apis in python",  # capitals ignored
        "Built  REST\tAPIs in Python",  # spacing ignored
        "- Built REST APIs in Python with FastAPI",  # list mark ignored
        '"Built REST APIs in Python"',  # quotes around it ignored
        "Software Engineer, Lakeside Payments Apr 2022 - Present",  # en dash vs hyphen
        "Packaged services with Docker and deployed them to AWS ECS.",  # across a line break
    ],
)
def test_lines_in_the_resume_pass(line):
    assert check(line, RESUME)


@pytest.mark.parametrize(
    "line",
    [
        "Built Kubernetes operators in Go.",  # made up
        "Led a team of 12 engineers",  # made up
        "Built REST APIs in Rust",  # one word changed
        "",
        None,
    ],
)
def test_lines_not_in_the_resume_fail(line):
    assert not check(line, RESUME)


def test_a_bare_heading_proves_nothing():
    assert not check("SKILLS", RESUME)
    assert not check("EXPERIENCE", RESUME, skill="Python")


def test_one_word_proves_only_the_skill_it_names():
    assert check("Docker", RESUME, skill="Docker")
    assert not check("Docker", RESUME)  # in a chat answer there's no skill to name
    assert not check("FastAPI", RESUME, skill="Kubernetes")


def test_all_caps_line_passes_if_it_names_the_skill():
    assert is_weak("AWS (ECS, S3)")
    assert check("AWS (ECS, S3)", RESUME, skill="AWS")


def test_normalise():
    assert normalise("  A–B “C”  ") == 'a-b "c"'
