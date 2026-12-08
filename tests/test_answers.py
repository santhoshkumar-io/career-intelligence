"""V5: run the question set in tests/questions.yaml against real GPT.

Skipped, with the reason shown, when there's no API key. One test per question, so every
failure is listed by its id.

    pytest tests/test_answers.py -v -rs
"""

from pathlib import Path

import pytest
import yaml

from core import config
from core.answer import NOT_FOUND
from core.chat import OFF_TOPIC, Chat
from core.facts import build_table
from core.models import Answer
from core.upload import Uploads
from tests.test_chat_live import TODAY
from tests.test_chat_live import up as up  # noqa: F401  (the module fixture: files uploaded once)

QUESTIONS = yaml.safe_load((Path(__file__).parent / "questions.yaml").read_text(encoding="utf-8"))

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not config.api_key(), reason="no OPENAI_API_KEY in .env"),
]


def test_the_set_has_15_to_20_questions():
    assert 15 <= len(QUESTIONS) <= 20
    assert len({q["id"] for q in QUESTIONS}) == len(QUESTIONS)


def ask(q: dict, up: Uploads) -> Answer:
    chat = Chat()
    for earlier in q.get("history", []):
        chat.ask(earlier, q.get("picked"), up, TODAY)
    chat.ask(q["question"], q.get("picked"), up, TODAY)
    return chat.messages[-1].answer


def check(q: dict, got: Answer, up: Uploads) -> None:
    text = got.answer.lower()
    if q.get("off_topic"):
        assert got.answer == OFF_TOPIC
    if "type" in q:
        assert got.question_type == q["type"], f"sorted as {got.question_type}"
    if "job" in q:
        assert got.job_number == q["job"], f"answered about job {got.job_number}"
    if "not_found" in q:
        assert (got.answer == NOT_FOUND) == q["not_found"], got.answer
    if q.get("gaps_match_saved"):
        saved = up.matches[(up.resume.id, up.jobs[q["job"] - 1].id)]
        assert got.missing == [m.skill for m in saved if m.verdict == "no"]
        assert got.partly == [m.skill for m in saved if m.verdict == "partly"]
    if q.get("table_matches_cards"):
        assert got.table == build_table(up, TODAY)
    if "mentions_any" in q:
        assert any(w.lower() in text for w in q["mentions_any"]), got.answer
    if "proof_mentions_any" in q:
        proofs = " ".join(got.proof_lines).lower()
        assert any(w.lower() in proofs for w in q["proof_mentions_any"]), got.proof_lines
    if "no_proof_for" in q:
        skill = q["no_proof_for"].lower()
        assert not any(skill in p.lower() for p in got.proof_lines), got.proof_lines
        assert got.error is None


@pytest.mark.parametrize("q", QUESTIONS, ids=[q["id"] for q in QUESTIONS])
def test_question(q, up):  # noqa: F811
    got = ask(q, up)
    print(f"\n[{q['id']}] {got.question_type} job={got.job_number} | {got.answer[:160]}")
    check(q, got, up)
