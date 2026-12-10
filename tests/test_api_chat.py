"""V16: chat through the API, with fake models (decisions 0013, 0017)."""

import json

import pytest

from api.sse import parse
from core import config, limits
from core.answer import finish
from core.chat import OFF_TOPIC
from core.models import AnswerReply
from tests.fakes import FakeAnswerer, FakeSorter
from tests.test_api_files import RESUME_FILE, Api, error_of, job_files, make_client

SSE = {"Accept": "text/event-stream"}
GOOD = "Data analyst with 5+ years of experience in SQL and Python."  # a line in the resume
BAD = "Led a team of 40 engineers at NASA."  # not in the resume: dropped by the proof check


class Streamed:
    """Looks like core.answer.AnswerStream: iterate for the text, then `result`."""

    def __init__(self, reply: AnswerReply, facts):
        self.reply, self.facts = reply, facts
        self.result = None

    def __iter__(self):
        words = self.reply.answer.split(" ")
        for i, word in enumerate(words):
            yield word if i == len(words) - 1 else word + " "
        self.result = finish(self.reply, self.facts)


class StreamingAnswerer:
    def __init__(self, reply: AnswerReply):
        self.reply = reply
        self.calls = 0

    def __call__(self, question, history, facts):
        self.calls += 1
        return Streamed(self.reply, facts)


class Boom:
    """An answerer that breaks in a way nobody planned for."""

    def __call__(self, question, history, facts):
        raise RuntimeError("Jane Doe secret text")


REPLY = AnswerReply(
    answer="You have strong SQL and Python experience from your analyst roles.",
    proof_lines=[GOOD, BAD],
    not_found=False,
)


def chat_api(**models) -> Api:
    client = make_client(**models)
    client.__enter__()
    api = Api(client)
    api.upload([RESUME_FILE, *job_files(1, 2)])
    return api


def ask(api: Api, question: str, job_id=None, stream=True):
    return api.post(
        "/chat/messages",
        json={"question": question, "job_id": job_id},
        headers=SSE if stream else None,
    )


@pytest.fixture
def streaming():
    answerer = StreamingAnswerer(REPLY)
    api = chat_api(sorter=FakeSorter(), answerer=answerer)
    api.answerer = answerer
    yield api
    api.client.__exit__(None, None, None)


# ---------- Streaming ----------


def test_deltas_then_one_done_with_proof_checked(streaming):
    """Exit check: several deltas, then one done whose text equals them joined, with proof
    lines checked and dropped lines counted."""
    got = ask(streaming, "Tell me about my SQL experience")
    assert got.status_code == 200
    assert got.headers["content-type"].startswith("text/event-stream")
    assert got.headers["x-accel-buffering"] == "no"
    events = parse(got.text)
    deltas = [d["text"] for e, d in events if e == "delta"]
    assert len(deltas) > 3
    assert [e for e, _ in events][-1] == "done" and len(events) == len(deltas) + 1
    done = events[-1][1]
    assert done["answer"] == "".join(deltas) == REPLY.answer
    assert done["proof_lines"] == [GOOD]
    assert done["not_checked"] == 1
    assert done["question_type"] == "experience"


def test_the_chat_keeps_the_finished_answer(streaming):
    ask(streaming, "Tell me about my SQL experience")
    msgs = streaming.get("/chat/messages").json()["messages"]
    assert [(m["role"], m["note"]) for m in msgs] == [("user", False), ("assistant", False)]
    assert msgs[0]["text"] == "Tell me about my SQL experience"
    assert msgs[1]["answer"]["proof_lines"] == [GOOD]


def test_json_without_the_stream_header(streaming):
    got = ask(streaming, "Tell me about my SQL experience", stream=False)
    assert got.status_code == 200 and got.headers["content-type"] == "application/json"
    assert got.json()["answer"] == REPLY.answer and got.json()["not_checked"] == 1


def test_a_fixed_reply_is_one_delta_then_done():
    with make_client(sorter=FakeSorter(says={"poem": ("off_topic", None)}),
                     answerer=FakeAnswerer()) as c:
        api = Api(c)
        api.upload([RESUME_FILE])
        events = parse(ask(api, "Write me a poem").text)
        assert events == [
            ("delta", {"text": OFF_TOPIC}),
            ("done", events[1][1]),
        ]
        assert events[1][1]["answer"] == OFF_TOPIC


def test_a_model_failure_is_a_normal_done_with_error():
    with make_client(sorter=FakeSorter(), answerer=FakeAnswerer(fail=1)) as c:
        api = Api(c)
        api.upload([RESUME_FILE])
        got = ask(api, "Do I know SQL?")
        assert got.status_code == 200
        done = parse(got.text)[-1]
        assert done[0] == "done" and done[1]["error"]
        assert done[1]["answer"] == done[1]["error"]


def test_an_unexpected_break_mid_stream_is_an_error_event():
    with make_client(sorter=FakeSorter(), answerer=Boom()) as c:
        api = Api(c)
        api.upload([RESUME_FILE])
        got = ask(api, "Do I know SQL?")
        assert got.status_code == 200
        name, data = parse(got.text)[-1]
        assert name == "error" and data["error"]["code"] == "internal"
        assert data["error"]["request_id"] == got.headers["X-Request-ID"]
        assert "Jane" not in got.text and "secret" not in got.text
        # The lock was released: the next question goes through.
        assert ask(api, "Do I know SQL?").status_code == 200


# ---------- Jobs, removed jobs, picker ----------


def test_asking_about_a_removed_job_makes_no_model_call():
    """Exit check: the fixed reply, and the fake models record 0 calls."""
    sorter, answerer = FakeSorter(), FakeAnswerer()
    with make_client(sorter=sorter, answerer=answerer) as c:
        api = Api(c)
        st = api.upload([RESUME_FILE, *job_files(1, 2)]).json()["state"]
        first = st["jobs"][0]
        assert first["label"] == "Software Engineer at Acme"
        api.delete(f"/jobs/{first['id']}")
        done = parse(ask(api, "How do I fit Software Engineer at Acme?").text)[-1][1]
        assert done["answer"] == (
            "That job post (Software Engineer at Acme) was removed, so I can't answer about it."
        )
        assert sorter.calls == [] and answerer.calls == []


def test_removing_a_job_adds_a_note_and_a_new_resume_clears_the_chat(streaming):
    ask(streaming, "Tell me about my SQL experience")
    jid = streaming.state()["jobs"][1]["id"]
    streaming.delete(f"/jobs/{jid}")
    msgs = streaming.get("/chat/messages").json()["messages"]
    assert msgs[-1] == {
        "role": "assistant",
        "text": "Software Engineer at Acme (2) was removed.",
        "answer": None,
        "note": True,
    }
    other = ("resume", ("cv2.txt", b"Jane Roe\n" + RESUME_FILE[1][1][1:], "text/plain"))
    streaming.upload([other])
    streaming.post("/resume/replacement", json={"accept": True})
    assert streaming.get("/chat/messages").json()["messages"] == []


def test_the_picked_job_is_passed_on(streaming):
    jid = streaming.state()["jobs"][1]["id"]
    sorter = FakeSorter(default=("skill_gaps", None))
    streaming.entry.chat.sorter = sorter
    done = parse(ask(streaming, "What am I missing?", job_id=jid).text)[-1][1]
    assert done["job_id"] == jid and done["job_label"] == "Software Engineer at Acme (2)"


def test_unknown_job_id_is_404(streaming):
    error_of(ask(streaming, "What am I missing?", job_id="nope"), 404, "not_found")


# ---------- Checks and limits ----------


def test_blank_and_too_long_questions_are_422(streaming):
    assert error_of(ask(streaming, "   "), 422, "invalid")["message"] == "Type a question first."
    err = error_of(ask(streaming, "x" * 2001), 422, "invalid")
    assert err["message"] == "Questions can be up to 2,000 characters. This one has 2,001."
    assert ask(streaming, "x" * 2000).status_code == 200
    assert streaming.answerer.calls == 1


def test_101st_question_in_an_hour_is_refused_and_not_saved(streaming):
    """Exit check: the 101st question gets 429 and isn't added to the chat."""
    limits.questions.take("testclient", 99)
    assert ask(streaming, "Do I know SQL?").status_code == 200  # the 100th
    before = streaming.get("/chat/messages").json()["messages"]
    got = ask(streaming, "Do I know Python?")  # the 101st
    err = error_of(got, 429, "rate_limited")
    assert err["message"].startswith("You've reached 100 questions this hour. Try again in")
    assert int(got.headers["Retry-After"]) == err["retry_after_seconds"]
    assert streaming.get("/chat/messages").json()["messages"] == before
    lines = [json.loads(x) for x in open(f"{config.LOG_DIR}/app.jsonl", encoding="utf-8")]
    refused = [x for x in lines if x.get("rate_limited")]
    assert refused[-1]["action"] == "question"
    assert refused[-1]["request_id"] == got.headers["X-Request-ID"]


def test_a_question_while_a_change_runs_gets_busy(streaming):
    with streaming.entry.lock:
        error_of(ask(streaming, "Do I know SQL?"), 409, "busy")
    assert streaming.state()["limits"]["questions_left"] == 100  # nothing used


def test_question_log_line_carries_the_request_id(streaming):
    got = ask(streaming, "Tell me about my SQL experience")
    lines = [json.loads(x) for x in open(f"{config.LOG_DIR}/app.jsonl", encoding="utf-8")]
    q = [x for x in lines if x.get("action") == "question"]
    assert q[-1]["request_id"] == got.headers["X-Request-ID"]
    assert q[-1]["proof_lines_dropped"] == 1


def test_sessions_never_see_each_others_chat(streaming):
    ask(streaming, "Tell me about my SQL experience")
    other = Api(streaming.client)
    assert other.get("/chat/messages").json()["messages"] == []


def test_two_tabs_never_see_each_others_files_or_chat(streaming):
    # Was a test of v1's screen (V9); the same promise, through the API.
    ask(streaming, "Tell me about my SQL experience")
    other = Api(streaming.client)
    st = other.state()
    assert st["resume"] is None and st["jobs"] == [] and st["fit"] == []
    assert other.get("/chat/messages").json()["messages"] == []
    assert len(streaming.get("/chat/messages").json()["messages"]) == 2
