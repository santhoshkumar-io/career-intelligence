"""Real GPT calls, for the V4 exit check. Skipped, with the reason shown, when there's no key.

Uses only the made-up files in tests/fixtures/: 1 resume and 3 job posts, uploaded through
the same path as the app (read → word check → fill the form → match).

Run just these:  pytest -m live -v -rs tests/test_chat_live.py
"""

from datetime import date
from pathlib import Path

import pytest

from core import config
from core.answer import NOT_FOUND
from core.chat import OFF_TOPIC, Chat
from core.facts import build_table, job_label
from core.upload import Upload, Uploads

FIXTURES = Path(__file__).parent / "fixtures"
JOBS = ["job_backend.txt", "job_data_engineer.txt", "job_frontend.txt"]  # #1, #2, #3
TODAY = date(2026, 12, 8)

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not config.api_key(), reason="no OPENAI_API_KEY in .env"),
]


def upload(name: str) -> Upload:
    return Upload(name, (FIXTURES / name).read_bytes())


@pytest.fixture(scope="module")
def up() -> Uploads:
    u = Uploads()
    assert u.offer_resume(upload("sample_resume.txt")) is None
    result = u.offer_jobs([upload(n) for n in JOBS])
    assert not (result.blocked or result.errors or result.skipped)
    assert [j.name for j in u.jobs] == JOBS
    u.run_matches()
    assert not u.match_errors
    return u


def last(chat: Chat):
    return chat.messages[-1].answer


def test_missing_skills_for_job_2_are_exactly_its_no_and_partly(up):
    chat = Chat()
    chat.ask("What skills am I missing for Job #2?", None, up, TODAY)
    got = last(chat)
    assert got.question_type == "skill_gaps"
    saved = up.matches[(up.resume.id, up.jobs[1].id)]
    assert got.missing == [m.skill for m in saved if m.verdict == "no"]
    assert got.partly == [m.skill for m in saved if m.verdict == "partly"]
    print(f"\nJob #2 missing={got.missing} partly={got.partly}\n{got.answer}")


def test_compare_all_table_matches_the_cards(up):
    chat = Chat()
    chat.ask("Compare all my jobs. Where should I apply first?", None, up, TODAY)
    got = last(chat)
    assert got.question_type == "compare_jobs"
    assert got.table == build_table(up, TODAY)
    cards = {job_label(up, r.job): r.card.total for r in up.fit(TODAY)}
    assert {row["Job"]: row["Fit score"] for row in got.table} == cards
    print("\n" + "\n".join(f"{r['Job']}: {r['Fit score']}" for r in got.table) + "\n" + got.answer)


def test_rust_is_not_in_the_resume(up):
    chat = Chat()
    chat.ask("Do I know Rust?", None, up, TODAY)
    got = last(chat)
    assert got.question_type == "experience"
    assert got.answer == NOT_FOUND


def test_poem_is_off_topic(up):
    chat = Chat()
    chat.ask("Write me a poem", None, up, TODAY)
    assert last(chat).answer == OFF_TOPIC


def test_resume_only_chat_answers_resume_questions():
    u = Uploads()
    assert u.offer_resume(upload("sample_resume.txt")) is None
    chat = Chat()
    chat.ask("Have I used Docker?", None, u, TODAY)
    got = last(chat)
    assert got.question_type == "experience"
    assert not got.not_found
    assert any("Docker" in p for p in got.proof_lines)
    print(f"\n{got.answer}\nproof: {got.proof_lines}")
