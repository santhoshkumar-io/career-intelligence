"""Screen code only. All logic lives in core/."""

from datetime import date

import streamlit as st

from core.chat import Chat
from core.facts import job_label
from core.models import Answer, JobForm, ResumeForm
from core.score import MUST_POINTS, NICE_POINTS, YEARS_POINTS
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

state = st.session_state
state.setdefault("uploads", Uploads())
state.setdefault("resume_box", 0)  # bump to empty the resume box
state.setdefault("jobs_box", 0)  # bump to empty the job posts box
state.setdefault("messages", [])  # (kind, text) from the last upload, shown once
state.setdefault("chat", Chat())
up: Uploads = state.uploads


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


# ---------- Resume ----------

resume_box = st.file_uploader(
    "Your resume", type=list(ALLOWED_TYPES), key=f"resume_{state.resume_box}"
)
if resume_box:
    with st.spinner("Filling in details…"):
        error = up.offer_resume(Upload(resume_box.name, resume_box.getvalue()))
    state.messages = [("error", error)] if error else []
    state.resume_box += 1
    st.rerun()

# ---------- Job posts ----------

jobs_box = st.file_uploader(
    "Job posts", type=list(ALLOWED_TYPES), accept_multiple_files=True, key=f"jobs_{state.jobs_box}"
)
if jobs_box:
    with st.spinner("Filling in details…"):
        result = up.offer_jobs([Upload(f.name, f.getvalue()) for f in jobs_box])
    if result.blocked:
        st.error(result.blocked)  # files stay in the box so the user can remove some
    else:
        state.messages = [("error", e) for e in result.errors] + [
            ("warning", s) for s in result.skipped
        ]
        state.jobs_box += 1
        st.rerun()

show_messages()

# ---------- Questions ----------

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
    title = job_label(up, row.job)  # "#2 Software Engineer at Acme" (upload order)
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
        picked = st.selectbox(
            "Which job?",
            [None, *range(1, len(up.jobs) + 1)],
            format_func=lambda n: "Compare all" if n is None else job_label(up, up.jobs[n - 1]),
        )
    for m in chat.messages:
        with st.chat_message(m.role):
            if m.answer:
                show_answer(m.answer)
            else:
                st.markdown(m.text)
    question = st.chat_input("Ask about fit, skill gaps, experience or interview prep")
    if question:
        with st.spinner("Thinking…"):
            chat.ask(question, picked, up, date.today())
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
