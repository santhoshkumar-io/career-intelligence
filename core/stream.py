"""Pull the growing `answer` text out of a structured reply while it streams (V11, decision 0013).

The answer form's first field is `answer`, so the streamed JSON starts `{"answer": "…`. The model
writes it a few characters at a time, and a chunk may end anywhere: inside the key, between `\\`
and the letter after it, or halfway through a `\\u00e9`. `AnswerText.feed` takes each chunk and
returns only the new, fully decoded text, holding back any part it can't decode yet.

Plain Python, no web framework and no OpenAI. The finished reply is still checked by Pydantic
afterwards; this is only for showing the words as they come.
"""

import re

KEY = re.compile(r'"answer"\s*:\s*"')
ESCAPES = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}


class AnswerText:
    """Feed it the streamed JSON chunk by chunk; it returns the new answer text each time."""

    def __init__(self, field: str = "answer"):
        self.key = KEY if field == "answer" else re.compile(rf'"{re.escape(field)}"\s*:\s*"')
        self.buffer = ""
        self.pos: int | None = None  # where the string's next undecoded character is
        self.done = False  # the closing quote was reached
        self.text = ""  # everything decoded so far

    def feed(self, chunk: str) -> str:
        """Add a chunk; return the text decoded from it (may be empty)."""
        self.buffer += chunk
        if self.done:
            return ""
        if self.pos is None:
            found = self.key.search(self.buffer)
            if not found:
                return ""
            self.pos = found.end()
        new = self._decode()
        self.text += new
        return new

    def _decode(self) -> str:
        out: list[str] = []
        buf, i = self.buffer, self.pos
        while i < len(buf):
            c = buf[i]
            if c == '"':
                self.done = True
                i += 1
                break
            if c != "\\":
                out.append(c)
                i += 1
                continue
            if i + 1 >= len(buf):
                break  # a "\" at the end of the chunk: wait for the next one
            kind = buf[i + 1]
            if kind in ESCAPES:
                out.append(ESCAPES[kind])
                i += 2
                continue
            if kind != "u":
                out.append(kind)  # not valid JSON; show the character rather than stop
                i += 2
                continue
            code = _hex(buf, i + 2)
            if code is None:
                break  # "\u00" so far: wait
            if 0xD800 <= code <= 0xDBFF:  # the first half of a pair, e.g. an emoji
                if i + 12 > len(buf):
                    break  # wait for the second half
                low = _hex(buf, i + 8) if buf[i + 6 : i + 8] == "\\u" else None
                if low is not None and 0xDC00 <= low <= 0xDFFF:
                    out.append(chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)))
                    i += 12
                    continue
                out.append("�")
                i += 6
                continue
            out.append(chr(code))
            i += 6
        self.pos = i
        return "".join(out)


def _hex(buf: str, at: int) -> int | None:
    digits = buf[at : at + 4]
    if len(digits) < 4:
        return None
    try:
        return int(digits, 16)
    except ValueError:
        return 0xFFFD  # bad escape: a replacement character, not a stall
