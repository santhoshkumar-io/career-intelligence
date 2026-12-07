"""Load the instructions to GPT from prompts/ (rule 4)."""

from pathlib import Path

PROMPTS = Path(__file__).parent.parent / "prompts"


def load(name: str) -> str:
    return (PROMPTS / f"{name}.md").read_text(encoding="utf-8")
