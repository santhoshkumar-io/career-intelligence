"""The upload, all at once (V10, decision 0010).

1. Code checks for every file first, in plain Python: the job count, copies, type, size, real
   type, length, and the word check. A file that fails them never reaches a model.
2. Then, at the same time, at most CONCURRENCY calls at once:
   - the resume form,
   - the resume's search pieces, embedded now (not at the first question),
   - each job form.
3. Each job's match starts as soon as its own form is back. Matching reads the resume *text*,
   so it doesn't wait for the resume form. If a new resume comes in, the job posts already kept
   are matched against it straight away too.
4. One file failing never blocks the others. A file whose form failed is kept aside for Retry.

The results are saved by (resume id, job id), as before. A resume that turns out not to be kept
(wrong box, neither, the user keeps the old one) has its matches and search pieces dropped.
Scores are still worked out by core/score.py from the saved matches.

No web framework here. The API calls `Uploads.offer(...)`, which runs `asyncio.run(run(...))`.
"""

import asyncio
import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Literal

from core import llm, search
from core.doc_type import Box, Verdict, decide, word_check, word_says_wrong_box
from core.forms import FormError
from core.models import JobForm, ResumeForm, SkillMatch
from core.read import read_file

if TYPE_CHECKING:
    from core.upload import KeptFile, Upload, Uploads

CONCURRENCY = 7  # model calls running at once, at most


# ---------- The model calls, as async functions ----------


@dataclass
class Models:
    fill_resume: Callable[[str], Awaitable[ResumeForm]]
    fill_job: Callable[[str], Awaitable[JobForm]]
    match_job: Callable[[str, JobForm], Awaitable[list[SkillMatch]]]
    embed: Callable[[list[str]], Awaitable[list[list[float]]]]


def _wrap(fn: Callable[..., Any]) -> Callable[..., Awaitable[Any]]:
    """An async function as it is; a plain one (a test fake) wrapped to run in the pipeline."""
    if inspect.iscoroutinefunction(fn):
        return fn

    async def call(*args: Any) -> Any:
        return fn(*args)

    return call


def _pick(obj: Any, name: str) -> Callable[..., Awaitable[Any]]:
    """`obj.<name>_async` if there is one (the real modules), else `obj.<name>`."""
    return _wrap(getattr(obj, f"{name}_async", None) or getattr(obj, name))


def models_for(up: "Uploads") -> Models:
    return Models(
        fill_resume=_pick(up.filler, "fill_resume"),
        fill_job=_pick(up.filler, "fill_job"),
        match_job=_pick(up.matcher, "match_job"),
        embed=_wrap(up.embedder or search.embed_async),
    )


# ---------- Progress, for a screen that shows each file as it goes (V15) ----------

Stage = Literal["checked", "form_done", "matched", "kept", "ask", "removed", "failed"]


@dataclass(frozen=True)
class Progress:
    """One step for one file. `message` is the user-facing text for removed or failed files,
    and the match error for a `matched` that failed."""

    stage: Stage
    box: Box
    file_id: str
    name: str
    message: str | None = None


OnEvent = Callable[[Progress], None] | None


def tell(on_event: OnEvent, *args: Any, **kwargs: Any) -> None:
    """Pass a Progress to the callback, if there is one. A broken callback never breaks the
    upload: progress is only for show."""
    if on_event is None:
        return
    try:
        on_event(Progress(*args, **kwargs))
    except Exception:
        pass


# ---------- What the pipeline works on and returns ----------


@dataclass
class Checked:
    """A file that passed every code check: read, and word-checked."""

    box: Box
    upload: "Upload"
    text: str
    word: Verdict


Kind = Literal["keep", "ask", "removed", "error", "failed"]


@dataclass
class Outcome:
    """What happened to one file. `failed` means its form couldn't be filled (kept for Retry)."""

    box: Box
    upload: "Upload"
    kind: Kind
    message: str | None = None
    kept: "KeptFile | None" = None
    ours: bool = False  # failed on our side: its upload slot is given back


@dataclass
class Report:
    blocked: str | None = None  # set → nothing in the batch was read or kept
    resume: list[str] = field(default_factory=list)  # messages about the resume
    errors: list[str] = field(default_factory=list)  # job posts that couldn't be read or filled
    skipped: list[str] = field(default_factory=list)  # job copies and wrong-box files


# ---------- 1. Code checks ----------


def check(up: "Uploads", box: Box, upload: "Upload") -> Checked | Outcome:
    """Every check that needs no model, in order. Returns the read file, or why it stops."""
    from core.upload import (
        check_file,
        check_real_type,
        check_words,
        wrong_box_message,
    )

    error = check_file(upload.name, len(upload.data)) or check_real_type(upload.name, upload.data)
    if error:
        return Outcome(box, upload, "error", error)
    result = read_file(upload.name, upload.data)
    if not result.ok:
        return Outcome(box, upload, "error", f"{upload.name}: {result.error}")
    too_long = check_words(box, upload.name, result.text)
    if too_long:
        return Outcome(box, upload, "error", too_long)
    word = word_check(result.text).verdict
    if word_says_wrong_box(box, word):
        return Outcome(box, upload, "removed", wrong_box_message(box, upload.name))
    return Checked(box, upload, result.text, word)


# ---------- 2 and 3. The model calls, at the same time ----------


async def run(
    up: "Uploads",
    resume: Checked | None,
    jobs: list[Checked],
    models: Models,
    limit: int | None = None,
    on_event: OnEvent = None,
) -> tuple[Outcome | None, list[Outcome]]:
    """Fill every form at once; match each job as soon as its form is back."""
    from core.upload import KeptFile, neither_message, wrong_box_message

    gate = asyncio.Semaphore(limit or CONCURRENCY)

    async def call(fn: Callable[..., Awaitable[Any]], *args: Any) -> Any:
        async with gate:
            return await fn(*args)

    # What to match against: the new resume's text, or the one already kept.
    if resume is not None:
        target: tuple[str, str] | None = (resume.upload.id, resume.text)
    elif up.resume is not None:
        target = (up.resume.id, up.resume.text)
    else:
        target = None

    async def match(job_id: str, name: str, form: JobForm) -> None:
        if target is None:
            return
        pair = (target[0], job_id)
        if pair in up.matches:
            return
        try:
            up.matches[pair] = await call(models.match_job, target[1], form)
            up.match_errors.pop(pair, None)
            tell(on_event, "matched", "jobs", job_id, name)
        except FormError as e:
            up.match_errors[pair] = str(e)
            tell(on_event, "matched", "jobs", job_id, name, str(e))

    async def form_for(c: Checked) -> Outcome:
        cached = up.forms.get(c.upload.id)  # the same file again this session: no new call
        try:
            if cached is not None:
                form = cached
            else:
                fill = models.fill_resume if c.box == "resume" else models.fill_job
                form = await call(fill, c.text)
                up.forms[c.upload.id] = form
        except FormError as e:
            return Outcome(c.box, c.upload, "failed", f"{c.upload.name}: {e}", ours=e.ours)
        tell(on_event, "form_done", c.box, c.upload.id, c.upload.name)
        kept = KeptFile(c.upload.name, c.upload.id, c.text, form)
        decided = decide(c.box, c.word, form.document_type)
        if decided == "wrong_box":
            return Outcome(c.box, c.upload, "removed", wrong_box_message(c.box, c.upload.name))
        if decided == "neither":
            return Outcome(c.box, c.upload, "removed", neither_message(c.upload.name))
        return Outcome(c.box, c.upload, decided, kept=kept)

    async def job_chain(c: Checked) -> Outcome:
        outcome = await form_for(c)
        if outcome.kind == "keep" and isinstance(outcome.kept.form, JobForm):
            await match(c.upload.id, c.upload.name, outcome.kept.form)  # right after its form
        return outcome

    async def embed_pieces(c: Checked) -> None:
        pieces = search.needs_search(c.text)
        if not pieces or search.has(up.session_id, c.upload.id):
            return
        try:
            vectors = await call(models.embed, [search.piece_text(p) for p in pieces])
            # In a thread: the first store loads Chroma (~2 s), which mustn't stall the calls.
            await asyncio.to_thread(search.store, up.session_id, c.upload.id, pieces, vectors)
        except Exception:  # never blocks the upload: the first question tries again
            pass

    tasks: list[Awaitable[Any]] = [job_chain(c) for c in jobs]
    if resume is not None:
        tasks.append(form_for(resume))
        tasks.append(embed_pieces(resume))
        # Job posts already kept are matched against the new resume straight away.
        tasks += [match(j.id, j.name, j.form) for j in up.jobs if isinstance(j.form, JobForm)]
    try:
        done = await asyncio.gather(*tasks)
    finally:
        await llm.close_async()
    job_outcomes = list(done[: len(jobs)])
    resume_outcome = done[len(jobs)] if resume is not None else None
    return resume_outcome, job_outcomes


async def match_missing(
    up: "Uploads", models: Models, limit: int | None = None, on_event: OnEvent = None
) -> None:
    """Match every kept job the current resume hasn't been matched against, all at once."""
    if up.resume is None:
        return
    gate = asyncio.Semaphore(limit or CONCURRENCY)
    resume = up.resume

    async def one(job: "KeptFile") -> None:
        pair = (resume.id, job.id)
        try:
            async with gate:
                up.matches[pair] = await models.match_job(resume.text, job.form)
            tell(on_event, "matched", "jobs", job.id, job.name)
        except FormError as e:
            up.match_errors[pair] = str(e)
            tell(on_event, "matched", "jobs", job.id, job.name, str(e))

    try:
        await asyncio.gather(*(one(j) for j in up.to_match()))
    finally:
        await llm.close_async()
