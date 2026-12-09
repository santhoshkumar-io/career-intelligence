"""Build samples/ from the made-up files in tests/fixtures/ (V6).

    python -m tests.make_samples

- samples/sample_resume.pdf: tests/fixtures/sample_resume.txt as a one-page PDF with real text.
- samples/job_1_backend.txt, job_2_data_engineer.txt, job_3_frontend.txt: copies of the job
  posts, numbered in the order to upload them (the same order as the tests).

tests/test_samples.py checks the samples still match the fixtures, so the README's expected
scores hold.
"""

from pathlib import Path

from tests.pdf_maker import _build

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures"
SAMPLES = ROOT / "samples"

RESUME = "sample_resume.txt"
JOBS = {
    "job_1_backend.txt": "job_backend.txt",
    "job_2_data_engineer.txt": "job_data_engineer.txt",
    "job_3_frontend.txt": "job_frontend.txt",
}

# Helvetica with the Windows character set, so "–" and "’" come out right (cp1252 bytes).
_FONT = b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
SIZE, LEADING, TOP, LEFT = 10.5, 14, 750, 60


def resume_pdf(text: str) -> bytes:
    """A one-page PDF with each line of the text as a line of real text."""
    ops = ["BT", f"/F1 {SIZE} Tf", f"{LEADING} TL", f"{LEFT} {TOP} Td"]
    for line in text.splitlines():
        safe = line.replace("\\", "\\\\").replace("(", r"\(").replace(")", r"\)")
        ops.append(f"({safe}) Tj T*")
    ops.append("ET")
    stream = "\n".join(ops).encode("cp1252")
    return _build(stream, resources=b"/Font << /F1 5 0 R >>", extra=_FONT)


def main() -> None:
    SAMPLES.mkdir(exist_ok=True)
    text = (FIXTURES / RESUME).read_text(encoding="utf-8")
    (SAMPLES / "sample_resume.pdf").write_bytes(resume_pdf(text))
    for sample, fixture in JOBS.items():
        (SAMPLES / sample).write_bytes((FIXTURES / fixture).read_bytes())
    print("wrote", ", ".join(sorted(p.name for p in SAMPLES.iterdir() if p.name != ".gitkeep")))


if __name__ == "__main__":
    main()
