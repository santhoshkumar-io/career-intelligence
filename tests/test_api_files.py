"""V15: files and scores through the API, with fake models (decisions 0015, 0017)."""

import json
import threading
from datetime import date

import pytest
from fastapi.testclient import TestClient

from api import body_limit
from api.main import create_app
from api.sse import parse
from core import config, limits
from core.upload import Upload, Uploads
from tests.fakes import FakeFiller, FakeMatcher
from tests.test_doc_type import JOB_POST, RESUME
from tests.test_pipeline import SlowModels, job_upload

V1 = "/api/v1"
SSE = {"Accept": "text/event-stream"}
NOW = 1_800_000_000.0  # 2027-01-15
TODAY = date.fromtimestamp(NOW)


def no_embed(texts):
    raise RuntimeError("no embeddings in these tests")  # the pipeline carries on without


def job_bytes(n: int) -> bytes:
    return f"Job {n}. {JOB_POST}".encode()


RESUME_FILE = ("resume", ("cv.txt", RESUME.encode(), "text/plain"))


def job_files(*ns: int) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [("jobs", (f"job{n}.txt", job_bytes(n), "text/plain")) for n in ns]


def make_client(**models) -> TestClient:
    models.setdefault("filler", FakeFiller())
    models.setdefault("matcher", FakeMatcher())
    models.setdefault("embedder", no_embed)
    app = create_app(clock=lambda: NOW, warm_up=False, **models)
    return TestClient(app, raise_server_exceptions=False)


class Api:
    """A client with its own session."""

    def __init__(self, client: TestClient):
        self.client = client
        self.sid = client.post(f"{V1}/sessions").json()["session_id"]
        self.h = {"X-Session-ID": self.sid}

    def get(self, path, **kw):
        return self.client.get(V1 + path, headers=self.h, **kw)

    def post(self, path, headers=None, **kw):
        return self.client.post(V1 + path, headers={**self.h, **(headers or {})}, **kw)

    def delete(self, path):
        return self.client.delete(V1 + path, headers=self.h)

    def upload(self, files, stream=False):
        return self.post("/files", files=files, headers=SSE if stream else None)

    def state(self) -> dict:
        got = self.get("/state")
        assert got.status_code == 200
        return got.json()

    @property
    def entry(self):
        return self.client.app.state.store.get(self.sid)


@pytest.fixture
def api():
    with make_client() as c:
        yield Api(c)


def error_of(reply, status, code) -> dict:
    assert reply.status_code == status, reply.text
    err = reply.json()["error"]
    assert err["code"] == code
    return err


# ---------- Upload and scores ----------


def test_upload_resume_and_5_jobs_scores_equal_core(api):
    """Exit check: 5 scored jobs, the same scores as calling core/ directly."""
    got = api.upload([RESUME_FILE, *job_files(1, 2, 3, 4, 5)])
    assert got.status_code == 200, got.text
    body = got.json()
    assert body["report"] == {"resume": [], "errors": [], "skipped": []}
    fit = body["state"]["fit"]
    assert len(fit) == 5 and all(r["card"] for r in fit)

    direct = Uploads(filler=FakeFiller(), matcher=FakeMatcher(), embedder=no_embed)
    direct.offer(Upload("cv.txt", RESUME.encode()), [job_upload(n) for n in range(1, 6)])
    want = [(r.job.label, r.card.total, r.card.must, r.card.nice, r.card.years_points)
            for r in direct.fit(TODAY)]
    have = [(r["label"], r["card"]["total"], r["card"]["must"], r["card"]["nice"],
             r["card"]["years_points"]) for r in fit]
    assert have == want
    assert [j["label"] for j in body["state"]["jobs"]] == [
        "Software Engineer at Acme", *(f"Software Engineer at Acme ({n})" for n in range(2, 6))
    ]


def test_state_shape(api):
    api.upload([RESUME_FILE, *job_files(1)])
    st = api.state()
    assert st["resume"]["name"] == "cv.txt" and st["resume"]["form"]["skills"]
    assert st["jobs"][0]["form"]["must_have"] == ["Python", "SQL"]
    card = st["fit"][0]["card"]
    assert card["must_points"] == 60 and card["nice_points"] == 20
    assert st["fit"][0]["matches"][0]["skill"] == "Python"
    assert st["limits"] == {
        "uploads_left": 28, "uploads_per_hour": 30, "questions_left": 100,
        "questions_per_hour": 100,
    }
    assert st["constants"]["max_job_posts"] == 5
    assert st["constants"]["max_question_chars"] == 2000


def test_stream_shows_each_match_before_done(api):
    """Exit check: each job's `matched` comes before `done`, and score cards stream."""
    got = api.upload([RESUME_FILE, *job_files(1, 2, 3)], stream=True)
    assert got.status_code == 200
    assert got.headers["content-type"].startswith("text/event-stream")
    assert got.headers["cache-control"] == "no-cache"
    events = parse(got.text)
    names = [e for e, _ in events]
    assert names[-1] == "done" and names.count("done") == 1
    matched = [d["file_id"] for e, d in events if e == "progress" and d["stage"] == "matched"]
    assert len(matched) == 3
    assert names.count("scored") == 3
    done = events[-1][1]
    assert {r["job_id"] for r in done["state"]["fit"]} == set(matched)
    # Each file goes checked → form_done → (matched) → kept.
    for fid in matched:
        stages = [d["stage"] for e, d in events if e == "progress" and d["file_id"] == fid]
        assert stages == ["checked", "form_done", "matched", "kept"]
    # A streamed card is the final card.
    final = {r["job_id"]: r["card"]["total"] for r in done["state"]["fit"]}
    for e, d in events:
        if e == "scored":
            assert d["card"]["total"] == final[d["job_id"]]


def test_stream_and_json_give_the_same_state():
    with make_client() as a, make_client() as b:
        x, y = Api(a), Api(b)
        js = x.upload([RESUME_FILE, *job_files(1, 2)]).json()
        ev = parse(y.upload([RESUME_FILE, *job_files(1, 2)], stream=True).text)[-1][1]
        assert js["state"]["fit"] == ev["state"]["fit"]
        assert js["report"] == ev["report"]


def test_a_failed_job_does_not_stop_the_others():
    """Exit check: one job's form fails (OpenAI down); the rest are kept and scored."""
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01, fail={2})
    with make_client(filler=models, matcher=models, embedder=no_embed) as c:
        api = Api(c)
        events = parse(api.upload([RESUME_FILE, *job_files(1, 2, 3)], stream=True).text)
        done = events[-1][1]
        assert len(done["state"]["jobs"]) == 2 and len(done["state"]["fit"]) == 2
        assert [f["name"] for f in done["state"]["failed"]] == ["job2.txt"]
        assert any("job2.txt" in m for m in done["report"]["errors"])
        failed = [d for e, d in events if e == "progress" and d["stage"] == "failed"]
        assert [d["name"] for d in failed] == ["job2.txt"]
        # It failed on our side, so its slot came back: 4 offered, 3 used.
        assert done["state"]["limits"]["uploads_left"] == 27


def test_no_early_cards_for_a_replacement_resume(api):
    api.upload([RESUME_FILE, *job_files(1)])
    other = ("resume", ("cv2.txt", RESUME.replace("Jane Doe", "John Roe").encode(),
                        "text/plain"))
    events = parse(api.upload([other], stream=True).text)
    assert not [e for e, _ in events if e == "scored"]
    assert events[-1][1]["state"]["pending_resume"]["name"] == "cv2.txt"


# ---------- Rate limits ----------


def test_31st_upload_in_an_hour_is_refused(api):
    """Exit check: the 31st upload in an hour gets 429 with Retry-After."""
    limits.uploads.take("testclient", 29)  # TestClient's address; 29 used already
    assert api.upload(job_files(1)).status_code == 200  # the 30th
    got = api.upload(job_files(2))  # the 31st
    err = error_of(got, 429, "rate_limited")
    assert err["message"].startswith("You've reached 30 file uploads this hour. Try again in")
    assert int(got.headers["Retry-After"]) == err["retry_after_seconds"] > 0


def test_refused_upload_is_logged_and_uses_nothing(api):
    for _ in range(30):
        limits.uploads.take("testclient", 1)
    got = api.upload(job_files(1))
    error_of(got, 429, "rate_limited")
    assert api.state()["jobs"] == []
    lines = [json.loads(x) for x in open(f"{config.LOG_DIR}/app.jsonl", encoding="utf-8")]
    refused = [x for x in lines if x.get("rate_limited")]
    assert refused and refused[-1]["request_id"] == got.headers["X-Request-ID"]


def test_our_failure_gives_the_slot_back():
    """Exit check: a file that failed on our side doesn't use a slot."""
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01, fail={1})
    with make_client(filler=models, matcher=models, embedder=no_embed) as c:
        api = Api(c)
        got = api.upload(job_files(1)).json()
        assert got["state"]["failed"] and got["state"]["limits"]["uploads_left"] == 30


def test_too_many_jobs_refuses_the_batch_and_uses_no_slot(api):
    got = api.upload(job_files(1, 2, 3, 4, 5, 6))
    err = error_of(got, 422, "too_many_jobs")
    assert err["message"].startswith("Up to 5 job posts.")
    st = api.state()
    assert st["jobs"] == [] and st["limits"]["uploads_left"] == 30


# ---------- Every v1 screen flow ----------


def test_replace_resume_yes_and_no(api):
    api.upload([RESUME_FILE, *job_files(1)])
    first = api.state()["resume"]["id"]
    other = ("resume", ("cv2.txt", RESUME.replace("Jane Doe", "John Roe").encode(),
                        "text/plain"))
    api.upload([other])
    no = api.post("/resume/replacement", json={"accept": False}).json()
    assert no["resume"]["id"] == first and no["pending_resume"] is None

    api.upload([("resume", ("cv3.txt", RESUME.replace("Jane", "Jo").encode(), "text/plain"))])
    yes = api.post("/resume/replacement", json={"accept": True}).json()
    assert yes["resume"]["name"] == "cv3.txt" and yes["pending_resume"] is None
    assert yes["fit"][0]["card"]  # matched against the new resume
    error_of(api.post("/resume/replacement", json={"accept": True}), 404, "not_found")


def test_unsure_yes_and_no():
    with make_client(filler=FakeFiller(says={"Jane Doe": "job_post"})) as c:
        api = Api(c)
        st = api.upload([RESUME_FILE, *job_files(1)]).json()["state"]
        assert st["resume"] is None and len(st["unsure"]) == 1
        unsure = st["unsure"][0]
        assert unsure["question"] == "Is this your resume?" and unsure["reason"] == "fake"
        kept = api.post(f"/unsure/{unsure['file']['id']}", json={"keep": True}).json()
        assert kept["resume"]["name"] == "cv.txt" and kept["unsure"] == []
        assert kept["fit"][0]["card"]  # matched once kept

        api.delete("/resume")
        again = ("resume", ("cv4.txt", (RESUME + "\nMore.").encode(), "text/plain"))
        st = api.upload([again]).json()["state"]
        fid = st["unsure"][0]["file"]["id"]
        gone = api.post(f"/unsure/{fid}", json={"keep": False}).json()
        assert gone["resume"] is None and gone["unsure"] == []
        error_of(api.post(f"/unsure/{fid}", json={"keep": True}), 404, "not_found")


def test_remove_job_keeps_its_label_and_notes_the_chat(api):
    st = api.upload([RESUME_FILE, *job_files(1, 2)]).json()["state"]
    from core.chat import Message

    api.entry.chat.messages.append(Message("user", "hi"))
    jid = st["jobs"][0]["id"]
    after = api.delete(f"/jobs/{jid}").json()
    assert [j["id"] for j in after["jobs"]] == [st["jobs"][1]["id"]]
    assert after["removed_jobs"] == [{"job_id": jid, "label": "Software Engineer at Acme"}]
    assert api.entry.chat.messages[-1].text == "Software Engineer at Acme was removed."
    assert api.entry.chat.messages[-1].note
    error_of(api.delete(f"/jobs/{jid}"), 404, "not_found")


def test_remove_resume_clears_the_chat(api):
    from core.chat import Message

    api.upload([RESUME_FILE, *job_files(1)])
    api.entry.chat.messages.append(Message("user", "hi"))
    after = api.delete("/resume").json()
    assert after["resume"] is None and after["fit"] == [] and len(after["jobs"]) == 1
    assert api.entry.chat.messages == []
    error_of(api.delete("/resume"), 404, "not_found")


def test_retry_failed_file():
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01, fail={1})
    with make_client(filler=models, matcher=models, embedder=no_embed) as c:
        api = Api(c)
        st = api.upload([RESUME_FILE, *job_files(1)]).json()["state"]
        fid = st["failed"][0]["file_id"]
        models.fail.clear()  # OpenAI is back
        got = api.post(f"/files/{fid}/retry").json()
        assert got["state"]["failed"] == [] and len(got["state"]["fit"]) == 1
        assert got["state"]["fit"][0]["card"]
        error_of(api.post(f"/files/{fid}/retry"), 404, "not_found")


def test_drop_failed_file():
    models = SlowModels(job_form=0.01, resume_form=0.01, match=0.01, fail={1})
    with make_client(filler=models, matcher=models, embedder=no_embed) as c:
        api = Api(c)
        fid = api.upload(job_files(1)).json()["state"]["failed"][0]["file_id"]
        assert api.delete(f"/files/{fid}").json()["failed"] == []
        error_of(api.delete(f"/files/{fid}"), 404, "not_found")


def test_retry_failed_match():
    with make_client(matcher=FakeMatcher(fail=1)) as c:
        api = Api(c)
        st = api.upload([RESUME_FILE, *job_files(1)]).json()["state"]
        row = st["fit"][0]
        assert row["card"] is None and row["error"]
        again = api.post(f"/jobs/{row['job_id']}/match").json()
        assert again["fit"][0]["error"] is None and again["fit"][0]["card"]


def test_duplicate_file_is_skipped(api):
    got = api.upload(job_files(1, 1)).json()
    assert got["report"]["skipped"] == ["job1.txt is the same file as job1.txt, so it was removed."]
    assert len(got["state"]["jobs"]) == 1
    again = api.upload(job_files(1)).json()
    assert "same file" in again["report"]["skipped"][0]


def test_wrong_box_and_bad_file_come_back_in_the_report(api):
    got = api.upload([
        ("jobs", ("cv.txt", RESUME.encode(), "text/plain")),
        ("jobs", ("fake.pdf", b"not a pdf", "application/pdf")),
    ])
    assert got.status_code == 200
    rep = got.json()["report"]
    assert any("looks like a resume" in m for m in rep["skipped"])
    assert any("fake.pdf" in m for m in rep["errors"])


def test_file_text(api):
    st = api.upload([RESUME_FILE]).json()["state"]
    got = api.get(f"/files/{st['resume']['id']}/text").json()
    assert got["text"].startswith("Jane Doe") and got["words"] == st["resume"]["words"]
    error_of(api.get("/files/nope/text"), 404, "not_found")


def test_nothing_sent_is_invalid(api):
    error_of(api.post("/files"), 422, "invalid")


# ---------- Busy, size, sessions ----------


def test_a_second_upload_while_one_runs_gets_busy():
    models = SlowModels(job_form=0.5, resume_form=0.5, match=0.01)
    with make_client(filler=models, matcher=models, embedder=no_embed) as c:
        api = Api(c)
        first: dict = {}
        t = threading.Thread(target=lambda: first.update(r=api.upload(job_files(1))))
        t.start()
        for _ in range(100):
            if api.entry.lock.locked():
                break
            threading.Event().wait(0.01)
        second = api.upload(job_files(2))
        t.join(10)
        error_of(second, 409, "busy")
        assert first["r"].status_code == 200
        assert api.state()["limits"]["uploads_left"] == 29  # the refused one used nothing


def test_body_over_the_cap_is_413(api, monkeypatch):
    monkeypatch.setattr(body_limit, "MAX_BODY_BYTES", 200)
    with make_client() as c:
        small = Api(c)
        got = small.upload(job_files(1))  # over 200 bytes, with Content-Length
        assert error_of(got, 413, "too_large")["message"].startswith("The upload is too large")

        def chunks():
            yield b"x" * 150
            yield b"x" * 150

        chunked = c.post(
            f"{V1}/files",
            headers={**small.h, "Content-Type": "multipart/form-data; boundary=zz"},
            content=chunks(),
        )
        error_of(chunked, 413, "too_large")


def test_sessions_never_see_each_others_files(api):
    other = Api(api.client)
    st = api.upload([RESUME_FILE, *job_files(1)]).json()["state"]
    seen = other.state()
    assert seen["resume"] is None and seen["jobs"] == []
    error_of(other.get(f"/files/{st['resume']['id']}/text"), 404, "not_found")
    error_of(other.delete(f"/jobs/{st['jobs'][0]['id']}"), 404, "not_found")


def test_upload_log_line_carries_the_request_id(api):
    got = api.upload([RESUME_FILE, *job_files(1)])
    lines = [json.loads(x) for x in open(f"{config.LOG_DIR}/app.jsonl", encoding="utf-8")]
    upload = [x for x in lines if x.get("action") == "upload"]
    assert upload[-1]["request_id"] == got.headers["X-Request-ID"]
    calls = [x for x in lines if x["kind"] == "call"]
    assert calls == [] or all(x["request_id"] == got.headers["X-Request-ID"] for x in calls)


def test_every_file_offered_counts_even_a_rejected_one(api):
    # Was a test of v1's screen (V9). A job post in the resume box is turned away by the word
    # check, but it was still offered, so it uses a slot like the job post beside it.
    job_in_resume_box = ("resume", ("jd.txt", JOB_POST.encode(), "text/plain"))
    got = api.upload([job_in_resume_box, *job_files(1)]).json()
    assert got["report"]["resume"] and got["state"]["resume"] is None
    assert got["state"]["limits"]["uploads_left"] == 28
