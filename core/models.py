"""The fixed forms GPT fills in. Pydantic checks every reply against these (rule 3).

Fields follow the Reference section of docs/product-plan.md.
"""

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

DocumentType = Literal["resume", "job_post", "other"]

# "2021-03" or "2021". A year alone is allowed so nobody has to invent a month.
DATE = re.compile(r"^\d{4}(-(0[1-9]|1[0-2]))?$")


class JobEntry(BaseModel):
    title: str | None = Field(description="Job title as written, or null if not given")
    company: str | None = Field(description="Company name as written, or null if not given")
    start: str = Field(description='Start date: "YYYY-MM", or "YYYY" if no month is written')
    end: str = Field(description='End date: "YYYY-MM", "YYYY", or "present"')
    summary: str = Field(description="One or two sentences on what the person did there")

    @field_validator("start")
    @classmethod
    def _start(cls, v: str) -> str:
        v = v.strip()
        if not DATE.match(v):
            raise ValueError(f'start must be "YYYY-MM" or "YYYY", got {v!r}')
        return v

    @field_validator("end")
    @classmethod
    def _end(cls, v: str) -> str:
        v = v.strip()
        if v.lower() == "present":
            return "present"
        if not DATE.match(v):
            raise ValueError(f'end must be "YYYY-MM", "YYYY" or "present", got {v!r}')
        return v


class Project(BaseModel):
    name: str
    summary: str
    skills: list[str]


class ResumeForm(BaseModel):
    document_type: DocumentType = Field(description="What this document really is")
    type_reason: str = Field(description="One short sentence: why that document_type")
    skills: list[str] = Field(description="Skills written in the document, as written")
    jobs: list[JobEntry]
    projects: list[Project]
    education: list[str] = Field(description="One line per degree or course, as written")


class JobForm(BaseModel):
    document_type: DocumentType = Field(description="What this document really is")
    type_reason: str = Field(description="One short sentence: why that document_type")
    title: str | None = Field(description="The job title, or null if not given")
    company: str | None = Field(description="The hiring company, or null if not given")
    must_have: list[str] = Field(description="Skills the post says are required")
    nice_to_have: list[str] = Field(description="Skills the post calls a plus or preferred")
    years_needed: int | None = Field(
        description="Minimum years of experience asked for, or null if not stated"
    )
    duties: list[str] = Field(description="What the person will do, one item per duty")


# ---------- V3: matching ----------

Verdict = Literal["yes", "partly", "no"]
SkillKind = Literal["must", "nice"]


class SkillVerdict(BaseModel):
    """What GPT returns for one skill. `kind` is not asked: code takes it from the job form."""

    skill: str = Field(description="The skill exactly as given in the list to check")
    verdict: Verdict = Field(
        description="yes: clearly shown; partly: related or weaker; no: not in the resume"
    )
    proof: str | None = Field(
        description="A short exact quote from the resume that shows it, or null for no"
    )


class MatchReply(BaseModel):
    matches: list[SkillVerdict]


class SkillMatch(BaseModel):
    """One job skill after the code's rules have been applied. What the score reads."""

    skill: str
    kind: SkillKind
    verdict: Verdict
    proof: str | None = None
    # V5: the quote GPT gave that wasn't found in the resume (or proved nothing).
    # The skill then counts as no.
    not_checked: str | None = None


# ---------- V4: chat ----------

QuestionType = Literal["skill_gaps", "experience", "interview_prep", "compare_jobs", "off_topic"]


class QuestionSort(BaseModel):
    """What GPT returns when it sorts a chat question."""

    question_type: QuestionType = Field(description="What kind of question this is")
    job_label: str | None = Field(
        description=(
            "The job post the question is about, copied exactly from the job lists given, "
            "or written as the question names it if it's in neither list; null if none"
        )
    )


class AnswerReply(BaseModel):
    """What GPT returns for an answer. The code adds the rest (see Answer)."""

    answer: str = Field(description="The answer, short, from the facts only")
    proof_lines: list[str] = Field(
        description="Short exact quotes from the resume text that support the answer"
    )
    not_found: bool = Field(
        description="True when the question asks about something the resume doesn't show"
    )


class Answer(BaseModel):
    """One chat reply as the screen shows it.

    `question_type` comes from the sort step. `missing`, `partly` and `table` are built by
    code from the saved match results and score cards, never by GPT.
    """

    answer: str
    question_type: QuestionType | None = None  # None: a fixed reply or an error
    proof_lines: list[str] = Field(default_factory=list)
    not_found: bool = False
    missing: list[str] = Field(default_factory=list)
    partly: list[str] = Field(default_factory=list)
    table: list[dict[str, Any]] = Field(default_factory=list)
    # V5: proof lines dropped because they weren't found in the resume (or proved nothing).
    not_checked: int = 0
    job_id: str | None = None  # the job the answer is about, if any (V9: ids, not numbers)
    job_label: str | None = None  # its fixed label, as shown on the screen
    error: str | None = None  # set when the reply is an error message from the app
    search_fallback: bool = False  # V12: the search failed; the whole resume was sent
