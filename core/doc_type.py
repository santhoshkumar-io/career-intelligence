"""Word check: does this text look like a resume or a job post? No GPT here.

Counts clues on each side. A side wins only if it has at least CLEAR_MARGIN more
clues than the other; anything closer is "unclear". The GPT check (V2) handles
what this misses.
"""

import re
from dataclasses import dataclass
from typing import Literal

Verdict = Literal["resume", "job_post", "unclear"]

CLEAR_MARGIN = 3
TOP_LINES = 10  # "near the top" = the first lines with text in them

# ---------- Job post clues ----------

JOB_PHRASES = {
    "we are looking for": r"\bwe\s*(?:are|'re)\s+looking\s+for\b",
    "you will": r"\byou\s*(?:will|'ll)\b",
    "join our team": r"\bjoin\s+our\s+team\b",
    "benefits": r"\bbenefits\b",
    "salary": r"\bsalary\b",
    "how to apply": r"\bhow\s+to\s+apply\b",
    "years required": (
        r"\b(?:minimum|at\s+least)\s+(?:of\s+)?\d+\+?\s*years?\b"
        r"|\b\d+\+?\s*years?\b[^.\n]{0,40}\brequired\b"
    ),
}
JOB_HEADINGS = ("responsibilities", "requirements", "qualifications", "about the role")

# ---------- Resume clues ----------

EMAIL = r"[\w.+-]+@[\w-]+\.[\w.-]+"
PHONE = r"(?<!\d)\+?\d[\d\s().-]{8,}\d(?!\d)"
LINKEDIN = r"linkedin\.com|\blinkedin\b"
RESUME_HEADINGS = ("experience", "education", "projects", "certifications")

MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
WHEN = rf"(?:{MONTH}\s*)?(?:\d{{1,2}}/)?(?:19|20)\d\d"
DATE_RANGE = rf"\b{WHEN}\s*(?:-|–|—|to)\s*(?:{WHEN}|present|current|now|date)\b"
SEVERAL_DATED_JOBS = 3  # this many date ranges → "several companies with dates"


@dataclass(frozen=True)
class Clues:
    resume: list[str]
    job_post: list[str]

    @property
    def verdict(self) -> Verdict:
        if len(self.resume) - len(self.job_post) >= CLEAR_MARGIN:
            return "resume"
        if len(self.job_post) - len(self.resume) >= CLEAR_MARGIN:
            return "job_post"
        return "unclear"


def word_check(text: str) -> Clues:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    low = text.lower()
    top = "\n".join(lines[:TOP_LINES]).lower()

    job = [name for name, pattern in JOB_PHRASES.items() if re.search(pattern, low)]
    job += [f"heading: {h}" for h in JOB_HEADINGS if _has_heading(lines, h)]

    resume = []
    if re.search(EMAIL, top):
        resume.append("email near the top")
    if re.search(PHONE, top):
        resume.append("phone near the top")
    if re.search(LINKEDIN, top):
        resume.append("LinkedIn near the top")
    resume += [f"heading: {h}" for h in RESUME_HEADINGS if _has_heading(lines, h)]
    ranges = len(re.findall(DATE_RANGE, low))
    if ranges:
        resume.append("date ranges")
    if ranges >= SEVERAL_DATED_JOBS:
        resume.append("several dated jobs")

    return Clues(resume=resume, job_post=job)


def _has_heading(lines: list[str], word: str) -> bool:
    """A short line that is mostly this word, e.g. "WORK EXPERIENCE" or "Requirements:"."""
    for line in lines:
        clean = line.lower().strip(" :-–—•*#|")
        if len(clean.split()) <= 4 and re.search(rf"\b{word}\b", clean):
            return True
    return False


# ---------- Word check + GPT together ----------

Box = Literal["resume", "jobs"]
Outcome = Literal["keep", "wrong_box", "ask", "neither"]
WANTED: dict[Box, str] = {"resume": "resume", "jobs": "job_post"}


def word_says_wrong_box(box: Box, word: Verdict) -> bool:
    """The word check alone is enough to remove the file (V1 rule). GPT isn't called."""
    other = "job_post" if box == "resume" else "resume"
    return word == other


def decide(box: Box, word: Verdict, gpt: str) -> Outcome:
    """Combine the word check and GPT's document_type, for a file that passed the word check.

    See "Telling a resume from a job post" in docs/product-plan.md.
    """
    wanted = WANTED[box]
    if word == "unclear":
        if gpt == wanted:
            return "keep"
        if gpt == "other":
            return "neither"
        return "wrong_box"
    if word == wanted:
        return "keep" if gpt == wanted else "ask"  # the two checks disagree
    return "wrong_box"  # word check says the other type: removed before GPT, kept for safety
