"""V12: monitoring. One log line per model call plus one per action, nothing personal in the
log, and LangSmith traces that carry no resume text.

The network is faked with httpx2 MockTransports under the real OpenAI SDK, so the real call
paths run (forms, matches, embeddings, the sort and the streamed answer) and nothing leaves
the machine.
"""

import json
from datetime import date
from pathlib import Path

import httpx2
import pytest

from core import config, llm, search, trace, usage
from core.chat import Chat
from core.log import log_path, read_lines
from core.models import AnswerReply, JobForm, MatchReply, QuestionSort, ResumeForm, SkillVerdict
from core.upload import Upload, Uploads

FIXTURES = Path(__file__).parent / "fixtures"
JOBS = ["job_backend.txt", "job_data_engineer.txt", "job_frontend.txt"]
TODAY = date(2026, 12, 9)
RESUME_TEXT = (FIXTURES / "sample_resume.txt").read_text(encoding="utf-8")
# A line that is in the resume, so the proof check keeps it.
PROOF = "Backend developer who builds data-heavy web services in Python."
SECRETS = ["ravi.kumar@example.com", "90000 22222", "+91", "Ravi Kumar", "Hyderabad", PROOF]

QUESTIONS = [
    ("Do I know Python?", "experience"),
    ("What am I missing for the first job?", "skill_gaps"),
    ("Which job should I apply to first?", "compare_jobs"),
    ("How do I prepare for the interview?", "interview_prep"),
    ("Write me a poem", "off_topic"),
]

RESUME = ResumeForm(
    document_type="resume",
    type_reason="r",
    skills=["Python", "SQL"],
    jobs=[],
    projects=[],
    education=[],
)
JOB = JobForm(
    document_type="job_post",
    type_reason="r",
    title="Dev",
    company=None,
    must_have=["Python"],
    nice_to_have=[],
    years_needed=None,
    duties=[],
)
MATCH = MatchReply(matches=[SkillVerdict(skill="Python", verdict="yes", proof=PROOF)])
ANSWER = AnswerReply(
    answer="Yes: ravi.kumar@example.com shows Python.", proof_lines=[PROOF], not_found=False
)
USAGE = {
    "input_tokens": 100,
    "input_tokens_details": {"cached_tokens": 0},
    "output_tokens": 20,
    "output_tokens_details": {"reasoning_tokens": 0},
    "total_tokens": 120,
}


def response(text: str, model: str) -> dict:
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": model,
        "status": "completed",
        "output": [
            {
                "type": "message",
                "id": "msg_1",
                "role": "assistant",
                "status": "completed",
                "content": [{"type": "output_text", "text": text, "annotations": []}],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
        "usage": USAGE,
    }


def stream_body(text: str, model: str) -> bytes:
    """The answer as server-sent events, cut into small pieces as the real API does."""
    done = response(text, model)
    start = {**done, "status": "in_progress", "output": [], "usage": None}
    item = {**done["output"][0], "status": "in_progress", "content": []}
    part = {"type": "output_text", "text": "", "annotations": []}
    events = [
        {"type": "response.created", "response": start},
        {"type": "response.output_item.added", "output_index": 0, "item": item},
        {
            "type": "response.content_part.added",
            "item_id": "msg_1",
            "output_index": 0,
            "content_index": 0,
            "part": part,
        },
    ]
    for i in range(0, len(text), 9):
        events.append(
            {
                "type": "response.output_text.delta",
                "item_id": "msg_1",
                "output_index": 0,
                "content_index": 0,
                "delta": text[i : i + 9],
                "logprobs": [],
            }
        )
    events.append({"type": "response.completed", "response": done})
    out = ""
    for n, e in enumerate(events):
        out += f"event: {e['type']}\ndata: {json.dumps({**e, 'sequence_number': n})}\n\n"
    return out.encode()


class Network:
    """Answers every OpenAI request by the form it asks for. Records what was sent."""

    def __init__(self):
        self.sent: list[dict] = []

    def handle(self, request):
        body = json.loads(request.content)
        self.sent.append(body)
        if request.url.path.endswith("/embeddings"):
            data = [
                {"object": "embedding", "index": i, "embedding": [1.0, float(i % 7), 0.5]}
                for i, _ in enumerate(body["input"])
            ]
            return httpx2.Response(
                200,
                json={
                    "object": "list",
                    "data": data,
                    "model": body["model"],
                    "usage": {"prompt_tokens": 40, "total_tokens": 40},
                },
            )
        name = body["text"]["format"]["name"]
        if name == "QuestionSort":
            asked = body["input"].rsplit("<<<QUESTION_START>>>", 1)[1]
            kind = next(t for q, t in QUESTIONS if q in asked)
            reply = QuestionSort(question_type=kind, job_label=None)
        else:
            reply = {"ResumeForm": RESUME, "JobForm": JOB, "MatchReply": MATCH}.get(name, ANSWER)
        text = reply.model_dump_json()
        if body.get("stream"):
            return httpx2.Response(
                200, content=stream_body(text, body["model"]),
                headers={"content-type": "text/event-stream"},
            )
        return httpx2.Response(200, json=response(text, body["model"]))

    async def handle_async(self, request):
        return self.handle(request)


@pytest.fixture
def network(monkeypatch):
    net = Network()
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    llm.use_transport(httpx2.MockTransport(net.handle), httpx2.MockTransport(net.handle_async))
    search.warm_up()
    yield net
    llm.use_transport()
    search.reset()


def upload(name: str) -> Upload:
    return Upload(name, (FIXTURES / name).read_bytes())


def full_run() -> Uploads:
    up = Uploads()
    report = up.offer(upload("sample_resume.txt"), [upload(n) for n in JOBS])
    assert not (report.resume or report.errors or report.skipped), report
    assert up.resume is not None and len(up.jobs) == 3
    up.fit(TODAY)
    chat = Chat()
    for question, _ in QUESTIONS:
        pieces = list(chat.ask_stream(question, None, up, TODAY))
        assert pieces, question
    return up


def test_one_line_per_model_call_plus_one_per_action(network):
    up = full_run()
    lines = read_lines()
    calls = [x for x in lines if x["kind"] == "call"]
    actions = [x for x in lines if x["kind"] == "action"]

    # Every request that reached the (fake) network has exactly one call line.
    assert len(calls) == len(network.sent)
    assert [a["action"] for a in actions] == ["upload"] + ["question"] * len(QUESTIONS)

    # The upload: 1 resume form + 3 job forms + 3 matches + 1 embedding of the pieces.
    upload_id = actions[0]["request_id"]
    steps = sorted(c["step"] for c in calls if c["request_id"] == upload_id)
    assert steps == sorted(["fill_resume"] + ["fill_job"] * 3 + ["match"] * 3 + ["embed"])
    assert actions[0]["model_calls"] == 8 and actions[0]["files"] == 4
    assert actions[0]["kept"] == 4 and actions[0]["failed"] == 0

    # Each question: its calls carry its request id, and its action line counts them.
    for action in actions[1:]:
        mine = [c for c in calls if c["request_id"] == action["request_id"]]
        assert action["model_calls"] == sum(c["tries"] for c in mine)
        assert action["input_tokens"] == sum(c["input_tokens"] for c in mine)
        assert mine[0]["step"] in ("sort", "embed")
    by_type = {a["question_type"]: a for a in actions[1:]}
    exp = [c for c in calls if c["request_id"] == by_type["experience"]["request_id"]]
    # The experience question: the sort, its search embedding (V11 prefetch) and the answer.
    assert sorted(c["step"] for c in exp) == ["answer", "embed", "sort"]
    off = [c for c in calls if c["request_id"] == by_type["off_topic"]["request_id"]]
    assert [c["step"] for c in off if c["step"] != "embed"] == ["sort"]

    # Each call is priced by its own model, embeddings included.
    embed = next(c for c in calls if c["step"] == "embed")
    assert embed["model"] == config.EMBED_MODEL
    assert embed["input_tokens"] == 40
    assert embed["cost_usd"] == pytest.approx(40 * 0.02 / 1e6)
    sort = next(c for c in calls if c["step"] == "sort")
    assert sort["model"] == config.ROUTER_MODEL
    assert sort["cost_usd"] == pytest.approx((100 * 0.10 + 20 * 0.50) / 1e6)
    assert all(c["session_id"] == up.session_id[:12] for c in lines)
    assert all(c["error"] is None for c in calls)


def test_the_log_holds_no_resume_line_email_or_phone(network):
    full_run()
    log = log_path().read_text(encoding="utf-8")
    assert log.count("\n") > 10  # the log isn't empty: the check below means something
    resume_lines = [x.strip() for x in RESUME_TEXT.splitlines() if len(x.strip()) > 12]
    for secret in [*SECRETS, *resume_lines, *(q for q, _ in QUESTIONS), "sample_resume"]:
        assert secret not in log, secret[:20]


def test_a_failed_call_logs_its_error_type_not_its_text(network, monkeypatch):
    def refused(request):
        return httpx2.Response(401, json={"error": {"message": "bad key ravi.kumar@example.com"}})

    network.handle = refused
    up = Uploads()
    up.offer(upload("sample_resume.txt"), [])
    calls = read_lines("call")
    assert calls and {c["error"] for c in calls if c["step"] != "embed"} == {
        "AuthenticationError"
    }
    assert "ravi.kumar" not in log_path().read_text(encoding="utf-8")


def test_a_rate_limited_question_is_one_action_line_with_no_calls():
    usage.refused("question", "abcdef1234567890")
    (line,) = read_lines()
    assert line["kind"] == "action" and line["rate_limited"] is True
    assert line["model_calls"] == 0 and line["session_id"] == "abcdef123456"


def test_log_functions_take_keyword_arguments_only():
    import inspect

    from core import log

    for fn in (log.log_call, log.log_action):
        params = inspect.signature(fn).parameters.values()
        assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params), fn.__name__


def test_the_log_file_rotates_at_5_files_of_5_mb():
    from logging.handlers import RotatingFileHandler

    from core import log

    log.log_action(
        request_id="r", session_id="s", action="question", model_calls=0, input_tokens=0,
        output_tokens=0, cost_usd=0.0, seconds=0.0,
    )
    (handler,) = log._file.handlers
    assert isinstance(handler, RotatingFileHandler)
    assert handler.maxBytes == 5 * 1024 * 1024 and handler.backupCount == 4
    assert Path(handler.baseFilename).name == "app.jsonl"


# ---------- LangSmith ----------


class Captured:
    """A requests-like session for the LangSmith client: keeps every body it is sent."""

    def __init__(self):
        self.bodies: list[bytes] = []
        self.headers: dict = {}

    def request(self, method, url, **kw):
        import requests

        data = kw.get("data")
        if data is None and kw.get("json") is not None:
            data = json.dumps(kw["json"]).encode()
        if hasattr(data, "read"):
            data = data.read()
        if isinstance(data, str):
            data = data.encode()
        self.bodies.append(data or b"")
        reply = requests.Response()
        reply.status_code = 200
        reply._content = b"{}"
        reply.url = url
        return reply

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def patch(self, url, **kw):
        return self.request("PATCH", url, **kw)

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def mount(self, *a, **kw):
        pass

    def close(self):
        pass


@pytest.fixture
def langsmith_on(monkeypatch):
    import langsmith

    monkeypatch.setenv("LANGSMITH_API_KEY", "lsv2-test")
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    monkeypatch.setenv("LANGSMITH_PROJECT", "cia-test")
    session = Captured()
    client = langsmith.Client(
        api_url="http://langsmith.invalid",
        api_key="lsv2-test",
        session=session,
        auto_batch_tracing=False,  # send each run at once, so the test can read it
        hide_inputs=trace._hide,
        hide_outputs=trace._hide,
        info={"version": "0.0.0"},
    )
    trace.use_client(client)
    yield session
    trace.use_client(None)


def test_with_langsmith_on_no_resume_text_is_sent(network, langsmith_on):
    import zlib

    full_run()
    sent = b"".join(langsmith_on.bodies)
    assert sent, "nothing was traced: the test would prove nothing"
    try:
        sent += zlib.decompress(sent)
    except zlib.error:
        pass
    text = sent.decode("utf-8", errors="replace")
    # The runs are there, with their names and metadata...
    for name in ("upload", "question", "fill_resume", "fill_job", "match", "embed", "sort",
                 "answer"):
        assert f'"{name}"' in text, name
    assert "request_id" in text and "proof_lines_dropped=" in text
    # ...and nothing from the files, the questions or the answers.
    resume_lines = [x.strip() for x in RESUME_TEXT.splitlines() if len(x.strip()) > 12]
    for secret in [*SECRETS, *resume_lines, *(q for q, _ in QUESTIONS), "sample_resume"]:
        assert secret not in text, secret[:20]


def test_with_no_langsmith_key_nothing_is_traced(monkeypatch):
    monkeypatch.delenv("LANGSMITH_API_KEY", raising=False)
    monkeypatch.setenv("LANGSMITH_TRACING", "true")
    assert not trace.enabled()
    with trace.span("question") as run:
        assert run.run is None
        run.tag("x")  # does nothing, raises nothing


# ---------- V16: the same through the API ----------


def api_run():
    """Upload and ask every question through the HTTP API (streamed), on the real call paths
    over the fake network. Returns the reply headers' request ids, in order."""
    from fastapi.testclient import TestClient

    from api.main import create_app
    from api.sse import parse

    with TestClient(create_app(warm_up=False)) as client:
        sid = client.post("/api/v1/sessions").json()["session_id"]
        h = {"X-Session-ID": sid}
        files = [("resume", ("sample_resume.txt", (FIXTURES / "sample_resume.txt").read_bytes(),
                             "text/plain"))]
        files += [("jobs", (n, (FIXTURES / n).read_bytes(), "text/plain")) for n in JOBS]
        got = client.post("/api/v1/files", headers={**h, "Accept": "text/event-stream"},
                          files=files)
        done = parse(got.text)[-1][1]
        assert done["report"] == {"resume": [], "errors": [], "skipped": []}
        assert len(done["state"]["fit"]) == 3
        ids = [got.headers["X-Request-ID"]]
        for question, _ in QUESTIONS:
            reply = client.post("/api/v1/chat/messages", json={"question": question},
                                headers={**h, "Accept": "text/event-stream"})
            assert [e for e, _ in parse(reply.text)][-1] == "done"
            ids.append(reply.headers["X-Request-ID"])
        return sid, ids


def test_through_the_api_one_line_per_call_plus_one_per_action(network):
    """V16 exit check: through the API, one line per model call and one per action, each
    action under the reply's X-Request-ID."""
    sid, ids = api_run()
    lines = read_lines()
    calls = [x for x in lines if x["kind"] == "call"]
    actions = [x for x in lines if x["kind"] == "action"]
    assert len(calls) == len(network.sent)
    assert [a["action"] for a in actions] == ["upload"] + ["question"] * len(QUESTIONS)
    assert [a["request_id"] for a in actions] == ids
    for action in actions:
        mine = [c for c in calls if c["request_id"] == action["request_id"]]
        assert action["model_calls"] == sum(c["tries"] for c in mine)
    assert all(x["session_id"] == sid[:12] for x in lines)


def test_through_the_api_the_log_holds_no_question_answer_or_resume_text(network):
    api_run()
    log = log_path().read_text(encoding="utf-8")
    assert log.count("\n") > 10
    resume_lines = [x.strip() for x in RESUME_TEXT.splitlines() if len(x.strip()) > 12]
    answer = ANSWER.answer
    for secret in [*SECRETS, *resume_lines, *(q for q, _ in QUESTIONS), answer, "sample_resume"]:
        assert secret not in log, secret[:20]
