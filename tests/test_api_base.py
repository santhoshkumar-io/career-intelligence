"""V14: the API base. Sessions, one error shape, health, Swagger (decision 0015)."""

import json
import re
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.deps import SessionDep, hold
from api.export_openapi import OUT, schema_text
from api.main import create_app
from core import usage
from core.session import EXPIRED, IDLE_SECONDS, new_id

ROOT = Path(__file__).resolve().parent.parent
V1 = "/api/v1"


class Clock:
    def __init__(self, now: float = 1_000_000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def app(clock):
    return create_app(clock=clock, warm_up=False)


@pytest.fixture
def client(app):
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


def new_session(client) -> str:
    got = client.post(f"{V1}/sessions")
    assert got.status_code == 201
    return got.json()["session_id"]


def assert_error(reply, status: int, code: str) -> dict:
    assert reply.status_code == status
    body = reply.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "retry_after_seconds", "request_id"}
    assert body["error"]["code"] == code
    assert body["error"]["request_id"] == reply.headers["X-Request-ID"]
    return body["error"]


# ---------- Sessions ----------


def test_create_use_wrong_and_expired_session(client, clock):
    """Exit check: 201, 200, 410, 410."""
    created = client.post(f"{V1}/sessions")
    assert created.status_code == 201
    sid = created.json()["session_id"]
    assert created.json()["idle_seconds"] == IDLE_SECONDS

    ok = client.get(f"{V1}/sessions/current", headers={"X-Session-ID": sid})
    assert ok.status_code == 200
    assert ok.json()["session_id"] == sid

    wrong = client.get(f"{V1}/sessions/current", headers={"X-Session-ID": "not-a-session"})
    assert assert_error(wrong, 410, "session_expired")["message"] == EXPIRED

    clock.now += 61 * 60
    late = client.get(f"{V1}/sessions/current", headers={"X-Session-ID": sid})
    assert assert_error(late, 410, "session_expired")["message"] == EXPIRED


def test_a_call_resets_the_idle_time(client, clock):
    sid = new_session(client)
    for _ in range(3):
        clock.now += 50 * 60
        assert client.get(f"{V1}/sessions/current", headers={"X-Session-ID": sid}).is_success


def test_missing_session_header_is_a_bad_request(client):
    assert_error(client.get(f"{V1}/sessions/current"), 400, "bad_request")


def test_start_over_clears_the_session(client):
    sid = new_session(client)
    gone = client.delete(f"{V1}/sessions/current", headers={"X-Session-ID": sid})
    assert gone.status_code == 204
    again = client.get(f"{V1}/sessions/current", headers={"X-Session-ID": sid})
    assert_error(again, 410, "session_expired")


def test_sessions_are_separate_and_random(client):
    a, b = new_session(client), new_session(client)
    assert a != b
    assert re.fullmatch(r"[0-9a-f]{32}", a)


def test_session_ids_are_128_bit():
    ids = {new_id() for _ in range(100)}
    assert len(ids) == 100
    assert all(re.fullmatch(r"[0-9a-f]{32}", i) for i in ids)


def test_sweep_clears_expired_sessions(app, client, clock):
    store = app.state.store
    new_session(client)
    new_session(client)
    clock.now += 30 * 60
    keep = new_session(client)
    clock.now += 31 * 60  # the first two are now 61 minutes idle
    assert store.sweep() == 2
    assert len(store) == 1
    assert store.get(keep) is not None


# ---------- One change at a time ----------


def test_two_changes_at_once_one_gets_busy(app, client):
    """Exit check: two parallel mutating requests on one session → one succeeds, one 409."""
    inside, release = threading.Event(), threading.Event()

    @app.post(f"{V1}/test-slow-change")
    def slow_change(entry: SessionDep) -> dict:
        with hold(entry):
            inside.set()
            release.wait(5)
        return {"done": True}

    sid = new_session(client)
    headers = {"X-Session-ID": sid}
    first: dict = {}
    t = threading.Thread(
        target=lambda: first.update(r=client.post(f"{V1}/test-slow-change", headers=headers))
    )
    t.start()
    assert inside.wait(5)
    second = client.post(f"{V1}/test-slow-change", headers=headers)
    release.set()
    t.join(5)
    assert first["r"].status_code == 200
    err = assert_error(second, 409, "busy")
    assert "still running" in err["message"]
    # And once the first is done, the next change goes through.
    release.set()
    assert client.post(f"{V1}/test-slow-change", headers=headers).status_code == 200


def test_reads_are_not_blocked_by_a_change(app, client):
    from api.store import Entry

    sid = new_session(client)
    entry: Entry = app.state.store.get(sid)
    with entry.lock:  # a change is running
        assert client.get(f"{V1}/sessions/current", headers={"X-Session-ID": sid}).is_success
        busy = client.delete(f"{V1}/sessions/current", headers={"X-Session-ID": sid})
        assert_error(busy, 409, "busy")


# ---------- Errors ----------


def test_unexpected_exception_gives_plain_500(app, client):
    """Exit check: the 500 shape, with no exception text."""

    @app.get(f"{V1}/test-boom")
    def boom() -> dict:
        raise RuntimeError("Jane Doe, jane@example.com, secret resume line")

    got = client.get(f"{V1}/test-boom")
    err = assert_error(got, 500, "internal")
    assert err["message"] == "Something went wrong on our side. Please try again."
    for leak in ("Jane", "jane@example.com", "secret", "RuntimeError", "Traceback"):
        assert leak not in got.text


def test_unknown_path_and_method_use_the_error_shape(client):
    assert_error(client.get(f"{V1}/nothing-here"), 404, "not_found")
    assert_error(client.put(f"{V1}/health"), 405, "bad_request")


def test_validation_error_uses_the_error_shape(app, client):
    from pydantic import BaseModel

    class Body(BaseModel):
        question: str

    @app.post(f"{V1}/test-validate")
    def validate(body: Body) -> dict:
        return {}

    got = client.post(f"{V1}/test-validate", json={"nope": "Jane Doe secret"})
    err = assert_error(got, 422, "invalid")
    assert "question" in err["message"]
    assert "Jane" not in got.text


def test_every_reply_has_a_request_id(client):
    for reply in (client.get(f"{V1}/health"), client.post(f"{V1}/sessions")):
        assert re.fullmatch(r"[0-9a-f]{12}", reply.headers["X-Request-ID"])
    a = client.get(f"{V1}/health").headers["X-Request-ID"]
    b = client.get(f"{V1}/health").headers["X-Request-ID"]
    assert a != b


def test_usage_action_uses_the_request_id_it_is_given():
    with usage.action("question", "s" * 32, request_id="abc123def456") as used:
        assert used.request_id == "abc123def456"
    with usage.action("question", "s" * 32) as used:
        assert re.fullmatch(r"[0-9a-f]{12}", used.request_id)


# ---------- Health and Swagger ----------


def test_health(client):
    got = client.get(f"{V1}/health")
    assert got.status_code == 200
    assert got.json() == {"status": "ok"}


def test_swagger_and_redoc_pages(client):
    assert "swagger-ui" in client.get("/api/docs").text
    assert "redoc" in client.get("/api/redoc").text.lower()
    assert client.get("/api/openapi.json").json()["info"]["title"]


def test_openapi_quality_bar(app):
    schema = app.openapi()
    info = schema["info"]
    assert info["title"] and info["version"] and "X-Session-ID" in info["description"]
    assert {t["name"] for t in schema["tags"]} >= {"Sessions", "Health"}
    assert all(t.get("description") for t in schema["tags"])
    assert schema["components"]["securitySchemes"]["SessionId"] == {
        "type": "apiKey",
        "in": "header",
        "name": "X-Session-ID",
        "description": "The id from `POST /api/v1/sessions`. One per browser tab.",
    }
    ids = []
    for path, ops in schema["paths"].items():
        for method, op in ops.items():
            where = f"{method.upper()} {path}"
            assert op.get("operationId"), where
            assert op.get("summary") and op.get("description"), where
            assert op.get("tags"), where
            ids.append(op["operationId"])
            for status, reply in op["responses"].items():
                if int(status) >= 400:
                    ref = reply["content"]["application/json"]["schema"]["$ref"]
                    assert ref.endswith("/ErrorBody"), where
                    assert reply["content"]["application/json"].get("example"), where
            assert "500" in op["responses"], where
            if op.get("security"):
                assert {"400", "410"} <= set(op["responses"]), where
    assert len(ids) == len(set(ids))


def test_committed_openapi_matches_the_app():
    """Exit check: docs/openapi.json is what the app generates. Fix: python -m api.export_openapi"""
    assert json.loads(OUT.read_text(encoding="utf-8")) == json.loads(schema_text())


def test_core_imports_no_web_framework():
    """Exit check: core/ imports neither FastAPI nor anything from api/."""
    pattern = re.compile(
        r"^\s*(from|import)\s+(fastapi|starlette|uvicorn|api)\b", re.MULTILINE
    )
    for path in (ROOT / "core").glob("*.py"):
        assert not pattern.search(path.read_text(encoding="utf-8")), path.name


def test_the_real_app_has_no_test_only_route(client):
    # tests/e2e_server.py adds POST /api/v1/e2e/limits for Playwright; the real app must not.
    assert all("/e2e/" not in getattr(r, "path", "") for r in client.app.routes)
    new_session(client)
    reply = client.post("/api/v1/e2e/limits", json={"uploads": 999, "questions": 999})
    assert reply.status_code in (404, 405)
