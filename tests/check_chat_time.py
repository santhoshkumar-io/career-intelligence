"""V11 exit check: 95% of 20 live questions show their first words in under 5 s
(decision 0013). The time to the full answer is printed too.

    python -m tests.check_chat_time

Uploads the sample resume and 3 job posts once, then asks the first 20 questions from
tests/questions.yaml (those that need no earlier messages), each in a new chat, through the
streamed path the app uses (Chat.ask_stream). For each it prints the time to the first words
and to the full answer. Needs OPENAI_API_KEY. Nothing from the files or answers is printed.
"""

import math
import time
from datetime import date
from pathlib import Path

import yaml

from core import search
from core.chat import Chat
from core.upload import Upload, Uploads

FIXTURES = Path(__file__).parent / "fixtures"
JOBS = ["job_backend.txt", "job_data_engineer.txt", "job_frontend.txt"]
COUNT = 20
TARGET_SECONDS = 5.0


def upload(name: str) -> Upload:
    return Upload(name, (FIXTURES / name).read_bytes())


def main() -> None:
    search.warm_up()
    up = Uploads()
    report = up.offer(upload("sample_resume.txt"), [upload(n) for n in JOBS])
    assert not (report.resume or report.errors or report.skipped), report
    up.fit(date.today())
    items = yaml.safe_load((Path(__file__).parent / "questions.yaml").read_text("utf-8"))
    items = [q for q in items if not q.get("history")][:COUNT]
    full: list[float] = []
    firsts: list[float] = []
    for q in items:
        picked = up.jobs[q["picked"] - 1].id if q.get("picked") else None
        chat = Chat()
        started = time.perf_counter()
        first = None
        for _ in chat.ask_stream(q["question"], picked, up, date.today()):
            if first is None:
                first = time.perf_counter() - started
        took = time.perf_counter() - started
        full.append(took)
        firsts.append(first if first is not None else took)
        got = chat.messages[-1].answer
        print(
            f"{q['id']:<32} first words {first or 0:4.1f} s  full {took:4.1f} s  "
            f"{got.question_type}{'  ERROR' if got.error else ''}"
        )
    for name, times in (("first words", firsts), ("full answer", full)):
        ranked = sorted(times)
        under = sum(t < TARGET_SECONDS for t in times)
        print(
            f"{name}: {under}/{len(times)} under {TARGET_SECONDS} s; p95 {p95(ranked):.1f} s; "
            f"median {ranked[len(ranked) // 2]:.1f} s; slowest {ranked[-1]:.1f} s"
        )
    print("PASS" if p95(sorted(firsts)) < TARGET_SECONDS else "FAIL")


def p95(ranked: list[float]) -> float:
    return ranked[math.ceil(0.95 * len(ranked)) - 1]


if __name__ == "__main__":
    main()
