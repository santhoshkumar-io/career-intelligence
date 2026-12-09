"""Screen code only. All logic lives in core/."""

import time
from datetime import date

import streamlit as st

from core import limits, search, usage
from core.chat import Chat
from core.facts import job_label
from core.models import Answer, JobForm, ResumeForm
from core.score import MUST_POINTS, NICE_POINTS, YEARS_POINTS
from core.session import EXPIRED, Session
from core.upload import (
    ALLOWED_TYPES,
    MAX_FILE_MB,
    MAX_JOB_POSTS,
    Fit,
    KeptFile,
    Upload,
    Uploads,
)

st.set_page_config(page_title="Career Intelligence Assistant")
st.title("Career Intelligence Assistant")
st.caption(
    f"PDF or .txt only, under {MAX_FILE_MB} MB each. 1 resume, up to {MAX_JOB_POSTS} job posts."
)

search.warm_up()  # V10: load the vector store in the background, once per process

state = st.session_state
now = time.time()
state.setdefault("uploads", Uploads())
state.setdefault("messages", [])  # (kind, text) from the last upload, shown once
state.setdefault("chat", Chat())
# V9: one session per tab. Everything the tab owns hangs off its id (decision 0008).
state.setdefault("session", Session(last_active=now, id=state.uploads.session_id))

if state.session.expired(now):
    old_up, old_chat = state.uploads, state.chat
    search.drop_session(state.session.id)
    state.uploads = Uploads(filler=old_up.filler, matcher=old_up.matcher)
    state.chat = Chat(sorter=old_chat.sorter, answerer=old_chat.answerer)
    state.session = Session(last_active=now, id=state.uploads.session_id)
    state.messages = [("warning", EXPIRED)]
    state.unsent = None
state.session.touch(now)
search.touch(state.session.id, now)
up: Uploads = state.uploads
ip_key = limits.key_for(st.context.ip_address)


def take_upload_slots(n: int) -> bool:
    """V9 rate limit. Every file offered counts; the batch is refused unread if it won't fit."""
    wait = limits.uploads.take(ip_key, n)
    if wait is None:
        return True
    state.messages = [("error", limits.uploads_refused(wait))]
    usage.refused("upload", up.session_id)  # V12: logged, and tagged in LangSmith
    return False


def give_back_failed_slots() -> None:
    """A file that failed on our side (OpenAI down, timeout, server error) doesn't count."""
    if up.our_failures:
        limits.uploads.refund(ip_key, up.our_failures)
        up.our_failures = 0


def show_text(name: str, text: str) -> None:
    with st.expander(f"{name}: {len(text.split())} words read"):
        st.text(text)


def bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items) or "_None found_"


def show_resume_form(form: ResumeForm) -> None:
    st.markdown("**Skills:** " + (", ".join(form.skills) or "_none found_"))
    st.markdown("**Jobs**")
    if form.jobs:
        rows = [
            {"Title": j.title or "", "Company": j.company or "", "Start": j.start, "End": j.end}
            for j in form.jobs
        ]
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.markdown("_None found_")
    if form.projects:
        st.markdown("**Projects**\n" + bullets([f"{p.name}: {p.summary}" for p in form.projects]))
    st.markdown("**Education**\n" + bullets(form.education))


def show_job_form(form: JobForm) -> None:
    years = form.years_needed if form.years_needed is not None else "not stated"
    st.markdown(f"**{form.title or 'Untitled role'}** at {form.company or 'company not named'}")
    st.markdown(f"**Years needed:** {years}")
    st.markdown("**Must have:** " + (", ".join(form.must_have) or "_none listed_"))
    st.markdown("**Nice to have:** " + (", ".join(form.nice_to_have) or "_none listed_"))
    st.markdown("**Duties**\n" + bullets(form.duties))


def show_file(f: KeptFile, remove_key: str) -> bool:
    """Show one kept file: its form, then its text. Returns True if Remove was clicked."""
    with st.container(border=True):
        left, right = st.columns([5, 1])
        left.markdown(f"**{f.name}**")
        clicked = right.button("Remove", key=remove_key)
        if isinstance(f.form, ResumeForm):
            show_resume_form(f.form)
        elif isinstance(f.form, JobForm):
            show_job_form(f.form)
        show_text(f.name, f.text)
    return clicked


def show_messages() -> None:
    for kind, text in state.messages:
        (st.error if kind == "error" else st.warning)(text)


# ---------- Upload: one form, one Analyse button (V10) ----------

with st.form("upload", clear_on_submit=True):
    resume_box = st.file_uploader("Your resume", type=list(ALLOWED_TYPES), key="resume_box")
    jobs_box = st.file_uploader(
        "Job posts", type=list(ALLOWED_TYPES), accept_multiple_files=True, key="jobs_box"
    )
    analyse = st.form_submit_button("Analyse", type="primary")

if analyse and (resume_box or jobs_box):
    resume = Upload(resume_box.name, resume_box.getvalue()) if resume_box else None
    jobs = [Upload(f.name, f.getvalue()) for f in jobs_box or []]
    count = len(jobs) + (resume is not None)
    if take_upload_slots(count):
        with st.spinner("Reading and matching your files…"):
            report = up.offer(resume, jobs)
        give_back_failed_slots()
        if report.blocked:
            limits.uploads.refund(ip_key, count)  # nothing was read: nothing counts
            state.messages = [("error", report.blocked)]
        else:
            state.messages = (
                [("error", m) for m in report.resume + report.errors]
                + [("warning", m) for m in report.skipped]
            )
    st.rerun()

show_messages()

# ---------- Questions ----------

for f in list(up.failed):
    st.error(f.message)
    retry, drop, _ = st.columns([1, 1, 3])
    if retry.button("Retry", key=f"retry_file_{f.upload.id}", type="primary"):
        if take_upload_slots(1):
            with st.spinner("Trying again…"):
                report = up.retry_failed(f.upload.id)
            give_back_failed_slots()
            state.messages = [("error", m) for m in report.resume + report.errors] + [
                ("warning", m) for m in report.skipped
            ]
        st.rerun()
    if drop.button("Remove", key=f"drop_file_{f.upload.id}"):
        up.drop_failed(f.upload.id)
        st.rerun()

for u in list(up.unsure):
    st.warning(
        f"**{u.file.name}**: {u.question}\n\n"
        "The word check and GPT don't agree on what this file is. "
        f"GPT says: _{u.file.form.type_reason}_"
    )
    yes, no, _ = st.columns([1, 1, 3])
    if yes.button("Yes", key=f"yes_{u.file.id}", type="primary"):
        up.confirm_unsure(u.file.id)
        st.rerun()
    if no.button("No, remove it", key=f"no_{u.file.id}"):
        up.reject_unsure(u.file.id)
        st.rerun()

if up.pending_resume:
    st.warning(
        "Replace your current resume?\n\n"
        f"Current: **{up.resume.name}**  \nNew: **{up.pending_resume.name}**"
    )
    yes, no, _ = st.columns([1, 1, 3])
    if yes.button("Yes, replace", type="primary"):
        up.replace_resume()
        st.rerun()
    if no.button("No, keep current"):
        up.keep_current_resume()
        st.rerun()

# ---------- Your fit (V3) ----------

VERDICT_LABEL = {"yes": "Yes", "partly": "Partly", "no": "No"}


def show_card(row: Fit) -> None:
    title = job_label(row.job)  # "Software Engineer at Acme": fixed while the job is kept
    with st.container(border=True):
        if row.error:
            st.error(f"**{title}**: {row.error}")
            if st.button("Retry", key=f"retry_{row.job.id}"):
                up.retry_match(row.job.id)
                st.rerun()
            return
        card = row.card
        if card is None:
            return
        st.markdown(f"### {title}")
        st.metric("Fit score", f"{card.total:.1f} / 100")
        needed = f"{card.years_needed} needed" if card.years_needed else "none stated"
        st.markdown(
            f"Must-have skills **{card.must:.1f} / {MUST_POINTS}** · "
            f"Nice-to-have **{card.nice:.1f} / {NICE_POINTS}** · "
            f"Years **{card.years_points:.1f} / {YEARS_POINTS}** "
            f"(you: {card.your_years:g}, {needed})"
        )
        st.markdown("**Missing:** " + (", ".join(card.missing) or "nothing"))
        if card.partly:
            st.markdown("**Partly there:** " + ", ".join(card.partly))
        if card.not_checked:
            st.markdown(
                "**Not checked:** "
                + ", ".join(card.not_checked)
                + " (the proof line wasn't found in your resume, or proves nothing on its own,"
                " so these count as missing)"
            )
        for note in card.notes:
            st.caption(note)
        with st.expander("Skill by skill, with proof from your resume"):
            for m in row.matches:
                proof = f': "{m.proof}"' if m.proof else ""
                if m.not_checked:
                    proof = f' (not checked: "{m.not_checked}")'
                kind = "must-have" if m.kind == "must" else "nice-to-have"
                st.markdown(f"- **{VERDICT_LABEL[m.verdict]}** {m.skill} ({kind}){proof}")


if up.resume or up.jobs:
    st.subheader("Your fit")
    if up.resume and up.jobs:
        if up.to_match():
            with st.spinner("Matching skills…"):
                up.run_matches()
        for row in up.fit(date.today()):
            show_card(row)
    elif up.resume:
        st.info("Add a job post to see your fit.")
    else:
        st.info("Add your resume to see your fit.")

# ---------- Chat (V4) ----------


def show_answer(a: Answer) -> None:
    st.markdown(a.answer)
    if a.missing or a.partly:
        st.markdown("**Missing:** " + (", ".join(a.missing) or "nothing"))
        st.markdown("**Partly there:** " + (", ".join(a.partly) or "nothing"))
    if a.table:
        st.dataframe(a.table, hide_index=True, width="stretch")
    if a.proof_lines:
        st.markdown("**From your resume**\n" + bullets([f'"{p}"' for p in a.proof_lines]))
    if a.not_checked:
        st.caption(
            f"Not checked: {a.not_checked} proof line(s) removed, because they weren't found "
            "in your resume or proved nothing on their own."
        )


chat: Chat = state.chat
chat.sync(up)
if not (up.resume or up.jobs):
    st.caption("Upload your resume or a job post to start chatting.")
else:
    st.subheader("Ask about your fit")
    picked = None
    if up.jobs:
        labels = {j.id: job_label(j) for j in up.jobs}
        picked = st.selectbox(
            "Which job?",
            [None, *labels],
            format_func=lambda i: "Compare all" if i is None else labels[i],
        )
    for m in chat.messages:
        if m.note:
            st.caption(m.text)
            continue
        with st.chat_message(m.role):
            if m.answer:
                show_answer(m.answer)
            else:
                st.markdown(m.text)
    if state.get("unsent"):
        wait, unsent = state.unsent
        st.error(limits.questions_refused(wait))
        st.caption("Your question wasn't sent. Copy it from here to ask again later:")
        st.code(unsent, language=None)
    question = st.chat_input("Ask about fit, skill gaps, experience or interview prep")
    if question and question.strip():
        wait = limits.questions.take(ip_key)  # V9: checked before any work
        if wait is not None:
            state.unsent = (wait, question)
            usage.refused("question", up.session_id)
        else:
            state.unsent = None
            with st.chat_message("user"):
                st.markdown(question)
            # V11: the answer text streams in; the rerun then shows the finished answer with
            # its checked proof lines, lists and table (decision 0013).
            with st.chat_message("assistant"):
                st.write_stream(chat.ask_stream(question, picked, up, date.today()))
        st.rerun()

# ---------- What the app has read ----------

if up.resume:
    st.subheader("Resume")
    if show_file(up.resume, "remove_resume"):
        up.remove_resume()
        state.messages = []
        st.rerun()

if up.jobs:
    st.subheader(f"Job posts ({len(up.jobs)} of {MAX_JOB_POSTS})")
    for job in up.jobs:
        if show_file(job, f"remove_{job.id}"):
            up.remove_job(job.id)
            state.messages = []
            st.rerun()
