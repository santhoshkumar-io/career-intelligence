"""Check real files by hand, for the V1 and V2 exit checks.

    python -m tests.check_real_files local_test_files            # read + word check
    python -m tests.check_real_files local_test_files --forms    # also fill the forms (GPT)

Prints no text from the files: only counts, clue names and the document type.
With --forms, files whose name has "resume" or "cv" in it are filled as resumes, the rest as
job posts.
"""

import sys
from pathlib import Path

from core.doc_type import word_check
from core.forms import FormError, fill_job, fill_resume
from core.read import read_file


def form_summary(name: str, text: str) -> str:
    is_resume = any(w in name.lower() for w in ("resume", "cv"))
    try:
        form = fill_resume(text) if is_resume else fill_job(text)
    except FormError as e:
        return f"  form: {e}"
    if is_resume:
        dated = sum(bool(j.start and j.end) for j in form.jobs)
        return (
            f"  form (resume): document_type={form.document_type}, jobs={len(form.jobs)}, "
            f"jobs with start and end={dated}, skills={len(form.skills)}, "
            f"projects={len(form.projects)}, education lines={len(form.education)}"
        )
    return (
        f"  form (job post): document_type={form.document_type}, "
        f"must_have={len(form.must_have)}, nice_to_have={len(form.nice_to_have)}, "
        f"years_needed={'set' if form.years_needed is not None else 'not stated'}, "
        f"duties={len(form.duties)}"
    )


def main(folder: str, forms: bool) -> None:
    files = sorted(p for p in Path(folder).iterdir() if p.suffix.lower() in (".pdf", ".txt"))
    if not files:
        print(f"No PDF or .txt files in {folder}")
        return
    for path in files:
        result = read_file(path.name, path.read_bytes())
        if not result.ok:
            print(f"{path.name}\n  {result.error}\n")
            continue
        clues = word_check(result.text)
        print(
            f"{path.name}\n"
            f"  words read: {len(result.text.split())}\n"
            f"  word check: {clues.verdict}\n"
            f"  resume clues ({len(clues.resume)}): {', '.join(clues.resume) or '-'}\n"
            f"  job post clues ({len(clues.job_post)}): {', '.join(clues.job_post) or '-'}"
        )
        if forms:
            print(form_summary(path.name, result.text))
        print()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "local_test_files", "--forms" in sys.argv)
