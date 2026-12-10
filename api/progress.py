"""Turn the pipeline's progress into upload events, and send each job's score card as soon as
it can be worked out (V15, decision 0017).

Jobs are only kept once the whole upload is done, so `Uploads.fit()` is empty while it runs.
A card is sent early, with `core.score.score` (the same function `fit()` uses), once both the
job's match and the resume's form are known. No card is sent early for a new resume that
replaces one already kept: those scores show only after "Yes, replace". The final state in the
`done` event is always the one to keep.
"""

from datetime import date

from api import mapping
from api import schemas as s
from api.sse import Emit
from core import score
from core.models import JobForm, ResumeForm
from core.pipeline import Progress
from core.upload import Uploads


class Progressor:
    def __init__(self, up: Uploads, new_resume_id: str | None, today: date, emit: Emit):
        self.up = up
        self.new_resume_id = new_resume_id
        self.today = today
        self.emit = emit
        self.matched: dict[str, str] = {}  # job id → name, matched without error
        self.sent: set[str] = set()

    def __call__(self, p: Progress) -> None:
        self.emit("progress", mapping.progress(p))
        if p.stage == "matched" and p.message is None:
            self.matched[p.file_id] = p.name
            self.send_cards()
        elif p.stage == "form_done" and p.box == "resume":
            self.send_cards()

    def _resume(self) -> tuple[str, ResumeForm] | None:
        """The resume the scores are about, if it's known yet and not waiting on a question."""
        if self.new_resume_id is not None:
            if self.up.resume is not None:  # a replacement: wait for "Yes, replace"
                return None
            form = self.up.forms.get(self.new_resume_id)
            return (self.new_resume_id, form) if isinstance(form, ResumeForm) else None
        if self.up.resume is not None and isinstance(self.up.resume.form, ResumeForm):
            return self.up.resume.id, self.up.resume.form
        return None

    def _job_form(self, job_id: str) -> JobForm | None:
        form = self.up.forms.get(job_id)
        if form is None:
            kept = self.up.job_by_id(job_id)
            form = kept.form if kept else None
        return form if isinstance(form, JobForm) else None

    def send_cards(self) -> None:
        resume = self._resume()
        if resume is None:
            return
        resume_id, resume_form = resume
        for job_id, name in self.matched.items():
            if job_id in self.sent:
                continue
            found = self.up.matches.get((resume_id, job_id))
            job_form = self._job_form(job_id)
            if found is None or job_form is None:
                continue
            card = score.score(found, job_form.years_needed, resume_form.jobs, self.today)
            self.sent.add(job_id)
            self.emit(
                "scored",
                s.ScoredEvent(
                    job_id=job_id, name=name, card=mapping.score_card(card), matches=found
                ),
            )
