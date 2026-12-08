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
