"""Cutting a resume into labelled pieces (V7). No GPT."""

from pathlib import Path

import pytest

from core.pieces import MAX_CHARS, cut, heading_of

SAMPLE = (Path(__file__).parent / "fixtures" / "sample_resume.txt").read_text(encoding="utf-8")


def test_the_sample_resume_is_cut_by_meaning():
    assert [p.label for p in cut(SAMPLE)] == [
        "Top of resume",
        "Summary",
        "Job: Software Engineer, Lakeside Payments",
        "Job: Junior Developer, Brightpath Edtech",
        "Project: Expense tracker",
        "Skills",
        "Education",
    ]


def test_each_job_piece_holds_its_own_lines_only():
    pieces = {p.label: p.text for p in cut(SAMPLE)}
    lakeside = pieces["Job: Software Engineer, Lakeside Payments"]
    assert "Packaged services with Docker and deployed them to AWS ECS." in lakeside
    assert "Django" not in lakeside
    assert "Maintained a Django web app" in pieces["Job: Junior Developer, Brightpath Edtech"]


def test_every_line_of_every_piece_is_in_the_resume():
    """So a proof line quoted from a piece passes the V5 proof check."""
    for piece in cut(SAMPLE):
        for line in piece.text.splitlines():
            assert line in SAMPLE


def test_nothing_is_lost():
    kept = "\n".join(p.text for p in cut(SAMPLE))
    for line in SAMPLE.splitlines():
        if line.strip() and not heading_of(line):
            assert line.strip() in kept


@pytest.mark.parametrize(
    "line, word",
    [
        ("EXPERIENCE", "experience"),
        ("Work Experience:", "experience"),
        ("## Technical Skills", "skills"),
        ("PROJECTS", "projects"),
        ("Built REST APIs with skills in Python and more", None),  # too long
        ("Education 2016", None),  # a digit: a line of content, not a heading
        ("Lakeside Payments", None),
    ],
)
def test_headings(line, word):
    assert heading_of(line) == word


def test_a_resume_with_no_headings_is_cut_into_paragraphs():
    text = "Jane Doe\njane@example.com\n\nI build APIs in Go.\n\nI like hiking."
    assert [p.label for p in cut(text)] == ["Part 1", "Part 2", "Part 3"]


def test_a_wrapped_project_line_stays_with_its_project():
    text = (
        "PROJECTS\n"
        "Chat bot – a support bot built with Python\n"
        "and deployed on AWS Lambda.\n"
        "Price tracker – scrapes prices daily\n"
    )
    pieces = cut(text)
    assert [p.label for p in pieces] == ["Project: Chat bot", "Project: Price tracker"]
    assert "AWS Lambda" in pieces[0].text


def test_a_long_piece_is_cut_into_parts():
    bullets = "\n".join(f"- Did task number {i} with a long description of it." for i in range(60))
    text = f"EXPERIENCE\nEngineer, Acme   2019 – Present\n{bullets}\nSKILLS\nGo"
    pieces = cut(text)
    parts = [p for p in pieces if p.label.startswith("Job: Engineer, Acme")]
    assert len(parts) > 1
    assert parts[1].label == "Job: Engineer, Acme (part 2)"
    assert all(len(p.text) <= MAX_CHARS for p in pieces)
    assert pieces[-1].label == "Skills"
