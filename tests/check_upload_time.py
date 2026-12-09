"""V10 exit check: 1 resume + 5 job posts are scored in under 30 s, with real OpenAI calls.

    python -m tests.check_upload_time [runs]

Each run starts from scratch in a new session: code checks, then every form, the resume
embedding and the matches at the same time (core/pipeline.py), then the scores. Needs
OPENAI_API_KEY. Prints the time per run and per step; nothing from the files is printed.
"""

import sys
import time
from datetime import date
from pathlib import Path

from core import search
from core.log import read_lines
from core.upload import Upload, Uploads

FIXTURES = Path(__file__).parent / "fixtures"
RESUME = "sample_resume.txt"
JOBS = [
    "job_backend.txt",
    "job_data_engineer.txt",
    "job_frontend.txt",
    "job_devops.txt",
    "job_ml_engineer.txt",
]
TARGET_SECONDS = 30


def upload(name: str) -> Upload:
    return Upload(name, (FIXTURES / name).read_bytes())


def one_run() -> tuple[float, int, float | None]:
    up = Uploads()
    started = time.perf_counter()
    report = up.offer(upload(RESUME), [upload(n) for n in JOBS])
    rows = up.fit(date.today())
    took = time.perf_counter() - started
    used = [x for x in read_lines("action") if x["action"] == "upload"][-1]  # V12: the log
    assert not (report.resume or report.errors or report.skipped), report
    assert up.resume is not None and len(up.jobs) == 5, "not every file was kept"
    assert all(r.card is not None for r in rows), "not every job was scored"
    assert search.has(up.session_id, up.resume.id), "the resume wasn't embedded"
    return took, used["model_calls"], used["cost_usd"]


def main() -> None:
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    search.warm_up()  # as the app does at start
    times = []
    for i in range(1, runs + 1):
        took, calls, cost = one_run()
        times.append(took)
        print(f"run {i}: {took:.1f} s, {calls} model calls, ${cost}")
    print(f"slowest {max(times):.1f} s, fastest {min(times):.1f} s (target < {TARGET_SECONDS} s)")
    print("PASS" if max(times) < TARGET_SECONDS else "FAIL")


if __name__ == "__main__":
    main()
