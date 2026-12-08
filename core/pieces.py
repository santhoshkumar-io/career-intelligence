"""Cut a resume's text into pieces by meaning, each with a label. No GPT (V7).

- One piece per section (Summary, Skills, Education, ...), split at its heading.
- Inside a work section, one piece per job: a new job starts at a line with a date range.
- Inside a projects section, one piece per project: a new project starts at a line that
  isn't a bullet.
- A resume with no headings is cut into paragraphs.
- A piece longer than MAX_CHARS is cut into parts ("Job: ... (part 2)").

Pieces keep the resume's own lines, so a proof line quoted from a piece is in the resume.
"""

import re
from dataclasses import dataclass

from core.doc_type import DATE_RANGE

# Words that make a short line a section heading.
SECTIONS = (
    "summary",
    "profile",
    "objective",
    "about me",
    "experience",
    "work history",
    "employment",
    "projects",
    "skills",
    "education",
    "certifications",
    "achievements",
    "awards",
    "publications",
    "languages",
    "interests",
)
WORK = ("experience", "work history", "employment")
PROJECTS = ("projects",)
MAX_HEADING_WORDS = 4
MAX_LABEL = 70
MAX_CHARS = 1200  # a longer piece is cut into parts, so one long job doesn't drown the rest
PART_CHARS = 700  # a part may end once it is this long, at a line that starts a new item
BULLET = re.compile(r"^\s*[-•*–·▪●]\s*")


@dataclass(frozen=True)
class Piece:
    label: str  # e.g. "Job: Software Engineer, Lakeside Payments"
    text: str  # the resume's own lines


def heading_of(line: str) -> str | None:
    """The section word if this line is a heading such as "WORK EXPERIENCE" or "Skills:"."""
    clean = line.lower().strip(" :-–—•*#|")
    if not clean or len(clean.split()) > MAX_HEADING_WORDS or re.search(r"\d", clean):
        return None
    for word in SECTIONS:
        if re.search(rf"\b{word}\b", clean):
            return word
    return None


def cut(text: str) -> list[Piece]:
    lines = text.splitlines()
    sections = _sections(lines)
    if sections is None:
        return _paragraphs(text)
    pieces: list[Piece] = []
    for title, word, body in sections:
        if not "".join(body).strip():
            continue
        if word in WORK:
            pieces += _split(body, _starts_job, "Job")
        elif word in PROJECTS:
            pieces += _split(body, _starts_project, "Project")
        else:
            pieces.append(Piece(title, _join(body)))
    return [part for piece in pieces for part in _limit(piece)]


# ---------- Sections ----------


def _sections(lines: list[str]) -> list[tuple[str, str | None, list[str]]] | None:
    """(label, section word, lines) per section, or None if the resume has no headings.
    The lines before the first heading (name, contact, often a summary) are "Top of resume"."""
    found = [(i, heading_of(line)) for i, line in enumerate(lines)]
    starts = [(i, w) for i, w in found if w]
    if not starts:
        return None
    out: list[tuple[str, str | None, list[str]]] = [("Top of resume", None, lines[: starts[0][0]])]
    for n, (i, word) in enumerate(starts):
        end = starts[n + 1][0] if n + 1 < len(starts) else len(lines)
        title = lines[i].strip(" :-–—•*#|").strip()
        out.append((title.title() if title.isupper() else title, word, lines[i + 1 : end]))
    return out


def _starts_job(line: str) -> bool:
    return bool(re.search(DATE_RANGE, line.lower()))


def _starts_new_item(line: str) -> bool:
    """A line that isn't a bullet and starts with a capital or digit. A wrapped line from
    the line before usually starts in lower case, so it stays with that line."""
    first = line.strip()[:1]
    return bool(first) and not BULLET.match(line) and (first.isupper() or first.isdigit())


_starts_project = _starts_new_item


def _split(body: list[str], starts, kind: str) -> list[Piece]:
    """One piece per job or project. Lines before the first start join the first piece."""
    groups: list[list[str]] = []
    for line in body:
        if starts(line) or not groups:
            groups.append([])
        groups[-1].append(line)
    pieces = []
    for group in groups:
        text = _join(group)
        if text:
            pieces.append(Piece(f"{kind}: {_name(text, kind)}", text))
    return pieces


def _name(text: str, kind: str) -> str:
    """A short name from the first line: the date range and long gaps removed."""
    first = text.splitlines()[0]
    if kind == "Job":
        first = re.sub(DATE_RANGE, "", first, flags=re.IGNORECASE)
    else:
        first = re.split(r"\s[–—:-]\s|:\s", first)[0]  # "Expense tracker – React ..." → name
    first = re.sub(r"\s{2,}", " ", BULLET.sub("", first)).strip(" ,|–—-")
    return first[:MAX_LABEL] or kind


def _paragraphs(text: str) -> list[Piece]:
    parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    pieces = [Piece(f"Part {i}", p) for i, p in enumerate(parts, 1)]
    return [part for piece in pieces for part in _limit(piece)]


def _limit(piece: Piece) -> list[Piece]:
    """Cut a long piece into parts at line breaks, preferring a line that starts a new item."""
    if len(piece.text) <= MAX_CHARS:
        return [piece]
    groups: list[list[str]] = [[]]
    size = 0
    for line in piece.text.splitlines():
        new_item = size >= PART_CHARS and _starts_new_item(line)
        if groups[-1] and (new_item or size + len(line) > MAX_CHARS):
            groups.append([])
            size = 0
        groups[-1].append(line)
        size += len(line) + 1
    return [
        Piece(f"{piece.label} (part {i})" if len(groups) > 1 else piece.label, _join(g))
        for i, g in enumerate(groups, 1)
        if _join(g)
    ]


def _join(lines: list[str]) -> str:
    return "\n".join(lines).strip("\n").strip()
