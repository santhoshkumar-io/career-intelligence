"""Check a proof line against the resume text. Plain Python, no GPT.

A proof line passes only if:
1. it appears in the resume text, ignoring spacing, capitals, dash and quote styles and a
   leading list mark ("- ", "• "), and
2. it is not too weak to prove anything: it has at least 2 words and isn't all capitals
   (a heading such as "SKILLS"), unless it names the skill it is meant to prove.
"""

import re

MIN_WORDS = 2

_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−"), "-")
_QUOTES = {ord("‘"): "'", ord("’"): "'", ord("“"): '"', ord("”"): '"'}
_LIST_MARK = re.compile(r"^\s*(?:[-*•●▪]+|\d+[.)])\s+")


def normalise(text: str) -> str:
    """Lower case, one dash and quote style, single spaces."""
    text = text.translate(_DASHES).translate(_QUOTES)
    return re.sub(r"\s+", " ", text).strip().lower()


def _clean_line(line: str) -> str:
    line = line.strip().strip('"').strip("'").strip()
    return _LIST_MARK.sub("", line).strip()


def is_weak(line: str, skill: str | None = None) -> bool:
    """Too short or a bare heading, and it doesn't even name the skill."""
    if skill and normalise(skill) in normalise(line):
        return False
    words = re.findall(r"[A-Za-z0-9+#.]+", line)
    letters = [c for c in line if c.isalpha()]
    all_caps = bool(letters) and all(c.isupper() for c in letters)
    return len(words) < MIN_WORDS or all_caps


def check(line: str | None, resume_text: str, skill: str | None = None) -> bool:
    """True if the proof line is really in the resume and proves something."""
    if not line:
        return False
    cleaned = _clean_line(line)
    if not cleaned:
        return False
    if normalise(cleaned) not in normalise(resume_text):
        return False
    return not is_weak(cleaned, skill)
