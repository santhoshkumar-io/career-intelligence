"""V16: the 18 questions in tests/questions.yaml, asked through the HTTP API (streamed), with
real GPT. Skipped, with the reason shown, when there's no API key.

The files are uploaded once through `POST /files`; each question starts from an empty chat
(as tests/test_answers.py does) and is checked with the same rules.

    pytest tests/test_answers_api.py -v -rs
"""

from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from api.sse import parse
from core import config
from core.models import Answer
from tests.test_answers import OPEN, QUESTIONS, check, job_id
from tests.test_chat_live import FIXTURES, JOBS, TODAY

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not config.api_key(), reason="no OPENAI_API_KEY in .env"),
]

SSE = {"Accept": "text/event-stream"}
NOON = datetime(TODAY.year, TODAY.month, TODAY.day, 12).timestamp()  # the app's "today"


@pytest.fixture(scope="module")
def api():
    client = TestClient(create_app(clock=lambda: NOON, warm_up=False))
    with client:
        sid = client.post("/api/v1/sessions").json()["session_id"]
        h = {"X-Session-ID": sid}
        files = [("resume", ("sample_resume.txt",
                             (FIXTURES / "sample_resume.txt").read_bytes(), "text/plain"))]
        files += [("jobs", (n, (FIXTURES / n).read_bytes(), "text/plain")) for n in JOBS]
        done = parse(client.post("/api/v1/files", headers={**h, **SSE}, files=files).text)[-1]
        assert done[0] == "done", done
        state = done[1]["state"]
        assert [j["name"] for j in state["jobs"]] == JOBS
        assert all(r["card"] for r in state["fit"]), state["fit"]
        yield client, h


def ask(client, h, question: str, picked: str | None) -> Answer:
    got = client.post("/api/v1/chat/messages", headers={**h, **SSE},
                      json={"question": question, "job_id": picked})
    assert got.status_code == 200, got.text
    events = parse(got.text)
    name, data = events[-1]
    assert name == "done", events[-1]
    deltas = "".join(d["text"] for e, d in events if e == "delta")
    answer = Answer.model_validate(data)
    # The streamed text is the answer, unless code replaced it afterwards: a "not found"
    # answer or an error shows the fixed text instead (decision 0013).
    assert deltas == answer.answer or answer.not_found or answer.error
    return answer


@pytest.mark.parametrize(
    "q", [q for q in QUESTIONS if q not in OPEN], ids=[q["id"] for q in QUESTIONS if q not in OPEN]
)
def test_question_through_the_api(q, api):
    client, h = api
    entry = client.app.state.store.get(h["X-Session-ID"])
    up = entry.uploads
    entry.chat.messages = []  # each question starts from an empty chat, as test_answers does
    picked = job_id(up, q.get("picked"))
    for earlier in q.get("history", []):
        ask(client, h, earlier, picked)
    got = ask(client, h, q["question"], picked)
    print(f"\n[{q['id']}] {got.question_type} job={got.job_label} | {got.answer[:160]}")
    check(q, got, up)
