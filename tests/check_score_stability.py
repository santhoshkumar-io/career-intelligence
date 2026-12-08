"""V3 exit check: 3 fresh runs on the same files give scores within 5 points of each other.

    python -m tests.check_score_stability

Each run starts from scratch: fills the forms, matches every job, then scores. Uses only the
made-up files in tests/fixtures/. Costs about 21 small GPT calls.
"""

from datetime import date
from pathlib import Path

from core.forms import fill_job, fill_resume
from core.match import match_job
from core.score import score

FIXTURES = Path(__file__).parent / "fixtures"
JOBS = ["job_backend.txt", "job_data_engineer.txt", "job_frontend.txt"]
RUNS = 3
LIMIT = 5.0
TODAY = date(2026, 12, 8)  # fixed, so years don't change between runs


def one_run() -> dict[str, float]:
    resume_text = (FIXTURES / "sample_resume.txt").read_text(encoding="utf-8")
    resume = fill_resume(resume_text)
    totals = {}
    for name in JOBS:
        job = fill_job((FIXTURES / name).read_text(encoding="utf-8"))
        matches = match_job(resume_text, job)
        totals[name] = score(matches, job.years_needed, resume.jobs, TODAY).total
    return totals


def main() -> None:
    runs = []
    for i in range(RUNS):
        runs.append(one_run())
        print(f"run {i + 1}: " + ", ".join(f"{k}={v:.1f}" for k, v in runs[-1].items()))
    ok = True
    print()
    for name in JOBS:
        scores = [r[name] for r in runs]
        spread = max(scores) - min(scores)
        ok &= spread <= LIMIT
        verdict = "ok" if spread <= LIMIT else "TOO WIDE"
        print(f"{name}: {', '.join(f'{s:.1f}' for s in scores)}  spread {spread:.1f}  {verdict}")
    print("\nPASS: every spread is within 5 points" if ok else "\nFAIL: a spread is over 5 points")


if __name__ == "__main__":
    main()
