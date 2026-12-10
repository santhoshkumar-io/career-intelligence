"""V20: the V10 and V11 timings again, measured through the running stack over HTTP.

    python -m tests.check_stack_time [base_url] [upload_runs]

Default base URL: http://localhost:8080 (`docker compose up`), so every call goes browser-side
through nginx to the API container, with real OpenAI calls.

- Upload: 1 resume + 5 job posts (the V10 files), each run in a new session, streamed as the
  screen does. Prints the time to the first score card and to the end.
- Chat: the first 20 questions from tests/questions.yaml that need no earlier messages (the V11
  set), streamed. Prints the time to the first words and to the full answer, and the p95.
  V11 asked each in a new chat in-process; here they share one session (the server keeps the last
  6 messages), so the answer prompt is a little longer.

Nothing from the files, questions or answers is printed: only ids, types and times.
"""

import json
import math
import sys
import time
from pathlib import Path

import httpx
import yaml

from tests.check_upload_time import FIXTURES, JOBS, RESUME

CHAT_JOBS = ["job_backend.txt", "job_data_engineer.txt", "job_frontend.txt"]  # as V11
COUNT = 20


def events(response: httpx.Response):
    name = None
    for line in response.iter_lines():
        if line.startswith("event:"):
            name = line[6:].strip()
        elif line.startswith("data:") and name:
            yield name, json.loads(line[5:])
            name = None


def new_session(client: httpx.Client) -> None:
    reply = client.post("/api/v1/sessions")
    reply.raise_for_status()
    client.headers["X-Session-ID"] = reply.json()["session_id"]


def upload(client: httpx.Client, resume: str, jobs: list[str]) -> tuple[float, float, dict]:
    files = [("resume", (resume, (FIXTURES / resume).read_bytes(), "text/plain"))]
    files += [("jobs", (n, (FIXTURES / n).read_bytes(), "text/plain")) for n in jobs]
    started = time.perf_counter()
    first = None
    done = None
    headers = {"Accept": "text/event-stream"}
    with client.stream("POST", "/api/v1/files", files=files, headers=headers) as reply:
        reply.raise_for_status()
        for name, data in events(reply):
            if name == "scored" and first is None:
                first = time.perf_counter() - started
            if name == "done":
                done = data
    took = time.perf_counter() - started
    assert done is not None, "no done event"
    return first or took, took, done


def p95(ranked: list[float]) -> float:
    return ranked[math.ceil(0.95 * len(ranked)) - 1]


def main() -> None:
    base = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
    runs = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    with httpx.Client(base_url=base, timeout=120) as client:
        print(f"Upload, 1 resume + {len(JOBS)} job posts, through {base}:")
        for i in range(1, runs + 1):
            new_session(client)
            first, took, done = upload(client, RESUME, JOBS)
            fit = done["state"]["fit"]
            scored = sum(1 for r in fit if r.get("card"))
            print(
                f"run {i}: first card {first:.1f} s, all {took:.1f} s, {scored}/{len(JOBS)} scored"
            )

        new_session(client)
        _, _, done = upload(client, RESUME, CHAT_JOBS)
        jobs = [j["id"] for j in done["state"]["jobs"]]
        items = yaml.safe_load((Path(__file__).parent / "questions.yaml").read_text("utf-8"))
        items = [q for q in items if not q.get("history")][:COUNT]
        firsts: list[float] = []
        fulls: list[float] = []
        print(f"\nChat, {len(items)} questions:")
        for q in items:
            body = {
                "question": q["question"],
                "job_id": jobs[q["picked"] - 1] if q.get("picked") else None,
            }
            started = time.perf_counter()
            first = None
            answer = None
            with client.stream(
                "POST", "/api/v1/chat/messages", json=body, headers={"Accept": "text/event-stream"}
            ) as reply:
                reply.raise_for_status()
                for name, data in events(reply):
                    if name == "delta" and first is None:
                        first = time.perf_counter() - started
                    if name == "done":
                        answer = data
            took = time.perf_counter() - started
            firsts.append(first if first is not None else took)
            fulls.append(took)
            kind = (answer or {}).get("question_type", "?")
            error = "  ERROR" if (answer or {}).get("error") else ""
            print(
                f"{q['id']:<32} first words {firsts[-1]:4.1f} s  full {took:4.1f} s  {kind}{error}"
            )
        for name, times in (("first words", firsts), ("full answer", fulls)):
            ranked = sorted(times)
            print(
                f"{name}: p95 {p95(ranked):.1f} s; median {ranked[len(ranked) // 2]:.1f} s; "
                f"slowest {ranked[-1]:.1f} s; {sum(t < 5 for t in times)}/{len(times)} under 5 s"
            )


if __name__ == "__main__":
    main()
