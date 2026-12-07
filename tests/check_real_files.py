"""Check real files by hand, for the V1 exit check.

    python -m tests.check_real_files local_test_files

For every PDF or .txt in the folder: can it be read, how many words, and what the
word check says it is. Prints no text from the files, only counts and clue names
(but the clue names say e.g. "email near the top", never the email itself).
"""

import sys
from pathlib import Path

from core.doc_type import word_check
from core.read import read_file


def main(folder: str) -> None:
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
            f"  job post clues ({len(clues.job_post)}): {', '.join(clues.job_post) or '-'}\n"
        )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "local_test_files")
