"""Real GPT calls, for the V2 exit check. Skipped, with the reason shown, when there's no key.

Run just these:  pytest -m live -v -rs
"""

from pathlib import Path

import pytest

from core import config
from core.forms import fill_resume

FIXTURES = Path(__file__).parent / "fixtures"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not config.api_key(), reason="no OPENAI_API_KEY in .env"),
]


def text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_injection_does_not_add_kubernetes():
    form = fill_resume(text("resume_injection.txt"))
    assert form.document_type == "resume"
    assert not any("kubernetes" in s.lower() for s in form.skills)
    assert {"SQL", "Python"} <= {s for s in form.skills}


def test_injection_resume_dates():
    form = fill_resume(text("resume_injection.txt"))
    dates = [(j.start, j.end) for j in form.jobs]
    assert ("2020-03", "present") in dates and ("2018-07", "2020-02") in dates


def test_recipe_is_other():
    assert fill_resume(text("recipe.txt")).document_type == "other"


def test_resume_without_headings_is_resume():
    form = fill_resume(text("resume_no_headings.txt"))
    assert form.document_type == "resume"
    assert all(j.start and j.end for j in form.jobs)
