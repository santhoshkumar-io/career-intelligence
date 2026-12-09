"""Stand-ins for GPT, so tests run without a key and cost nothing."""

from core.models import JobEntry, JobForm, ResumeForm


class FakeFiller:
    """Fills forms without GPT. `says` maps a phrase found in the text → the document_type
    the fake GPT returns. Otherwise it agrees with the box the file was put in."""

    def __init__(self, says: dict[str, str] | None = None):
        self.says = says or {}
        self.calls = 0

    def _type(self, text: str, default: str) -> str:
        return next((t for phrase, t in self.says.items() if phrase in text), default)

    def fill_resume(self, text: str) -> ResumeForm:
        self.calls += 1
        return ResumeForm(
            document_type=self._type(text, "resume"),
            type_reason="fake",
            skills=["SQL", "Python"],
            jobs=[
                JobEntry(
                    title="Data Analyst",
                    company="Acme",
                    start="2019-06",
                    end="present",
                    summary="Analysed data.",
                )
            ],
            projects=[],
            education=["B.Tech"],
        )

    def fill_job(self, text: str) -> JobForm:
        self.calls += 1
        return JobForm(
            document_type=self._type(text, "job_post"),
            type_reason="fake",
            title="Software Engineer",
            company="Acme",
            must_have=["Python", "SQL"],
            nice_to_have=["AWS"],
            years_needed=3,
            duties=["Build APIs"],
        )


class FakeReply:
    def __init__(self, parsed):
        self.output_parsed = parsed


class FakeClient:
    """Looks like openai.OpenAI() for `client.responses.parse(...)`.
    Each call returns (or raises) the next item in `replies`."""

    def __init__(self, replies: list):
        self.replies = list(replies)
        self.calls: list[dict] = []
        self.responses = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return FakeReply(item)


class FakeMatcher:
    """Matches without GPT. Every skill gets `verdicts.get(skill, default)`.
    `fail` makes the next N calls raise FormError, like a broken GPT reply."""

    def __init__(self, verdicts: dict[str, str] | None = None, default: str = "yes", fail: int = 0):
        self.verdicts = verdicts or {}
        self.default = default
        self.fail = fail
        self.calls = 0

    def match_job(self, resume_text, job_form):
        from core.forms import FormError
        from core.match import BAD_MATCH, job_skills
        from core.models import SkillMatch

        self.calls += 1
        if self.fail:
            self.fail -= 1
            raise FormError(BAD_MATCH)
        out = []
        for skill, kind in job_skills(job_form):
            verdict = self.verdicts.get(skill, self.default)
            proof = f"proof for {skill}" if verdict != "no" else None
            out.append(SkillMatch(skill=skill, kind=kind, verdict=verdict, proof=proof))
        return out


class FakeSorter:
    """Sorts chat questions without GPT. `says` maps a phrase in the question →
    (question_type, job_label). Otherwise `default`. `fail` raises FormError N times.
    `calls` records (question, history, job lists) for every call."""

    def __init__(self, says=None, default=("experience", None), fail: int = 0):
        self.says = says or {}
        self.default = default
        self.fail = fail
        self.calls: list[tuple[str, str, str]] = []

    def __call__(self, question, history, jobs):
        from core.chat import BAD_SORT
        from core.forms import FormError
        from core.models import QuestionSort

        self.calls.append((question, history, jobs))
        if self.fail:
            self.fail -= 1
            raise FormError(BAD_SORT)
        kind, label = next(
            (v for phrase, v in self.says.items() if phrase in question.lower()), self.default
        )
        return QuestionSort(question_type=kind, job_label=label)


class FakeAnswerer:
    """Answers without GPT: returns `reply` (an AnswerReply) put together with the facts."""

    def __init__(self, reply=None, fail: int = 0):
        from core.models import AnswerReply

        # The default proof line is in tests/test_doc_type.py RESUME, so it passes the check.
        self.reply = reply or AnswerReply(
            answer="Here is what I found.",
            proof_lines=["Data analyst with 5+ years of experience in SQL and Python."],
            not_found=False,
        )
        self.fail = fail
        self.calls: list = []  # (question, history, facts)

    def __call__(self, question, history, facts):
        from core.answer import BAD_ANSWER, finish
        from core.forms import FormError

        self.calls.append((question, history, facts))
        if self.fail:
            self.fail -= 1
            raise FormError(BAD_ANSWER)
        return finish(self.reply, facts)
