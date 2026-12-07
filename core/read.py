"""Turn an uploaded file into plain text. No GPT here."""

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader
from pypdf.errors import PdfReadError

CANT_READ = "Can't read this file"
# Fewer real characters than this means nothing useful came out (a scanned
# image often gives a few stray marks, or nothing at all).
MIN_CHARS = 20


@dataclass(frozen=True)
class ReadResult:
    text: str = ""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None


def read_file(name: str, data: bytes) -> ReadResult:
    """Read a PDF or .txt file. Returns the text, or an error message for the user."""
    kind = Path(name).suffix.lower()
    if kind == ".pdf":
        text = _read_pdf(data)
        reason = "no text found. It may be a scanned image"
    elif kind == ".txt":
        text = _read_txt(data)
        reason = "no text found"
    else:
        return ReadResult(error=f"{CANT_READ}: only PDF or .txt files")

    if text is None:
        return ReadResult(error=f"{CANT_READ}: the file is damaged or locked")
    text = _tidy(text)
    if sum(not c.isspace() for c in text) < MIN_CHARS:
        return ReadResult(error=f"{CANT_READ}: {reason}")
    return ReadResult(text=text)


def _read_pdf(data: bytes) -> str | None:
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            return None
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        return None


def _read_txt(data: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")  # never fails


def _tidy(text: str) -> str:
    """Trim trailing spaces and collapse runs of blank lines."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()
