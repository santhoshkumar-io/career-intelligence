"""Screen code only. All logic lives in core/."""

import streamlit as st

from core.upload import ALLOWED_TYPES, MAX_FILE_MB, MAX_JOB_POSTS, Upload, Uploads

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
up: Uploads = state.uploads


def show_text(name: str, text: str) -> None:
    with st.expander(f"{name}: {len(text.split())} words read"):
        st.text(text)


def show_messages() -> None:
    for kind, text in state.messages:
        (st.error if kind == "error" else st.warning)(text)


# ---------- Resume ----------

resume_box = st.file_uploader(
    "Your resume", type=list(ALLOWED_TYPES), key=f"resume_{state.resume_box}"
)
if resume_box:
    error = up.offer_resume(Upload(resume_box.name, resume_box.getvalue()))
    state.messages = [("error", error)] if error else []
    state.resume_box += 1
    st.rerun()

# ---------- Job posts ----------

jobs_box = st.file_uploader(
    "Job posts", type=list(ALLOWED_TYPES), accept_multiple_files=True, key=f"jobs_{state.jobs_box}"
)
if jobs_box:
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

# ---------- What the app has read ----------

if up.resume:
    st.subheader("Resume")
    left, right = st.columns([5, 1])
    with left:
        show_text(up.resume.name, up.resume.text)
    if right.button("Remove", key="remove_resume"):
        up.remove_resume()
        state.messages = []
        st.rerun()

if up.jobs:
    st.subheader(f"Job posts ({len(up.jobs)} of {MAX_JOB_POSTS})")
    for job in up.jobs:
        left, right = st.columns([5, 1])
        with left:
            show_text(job.name, job.text)
        if right.button("Remove", key=f"remove_{job.id}"):
            up.remove_job(job.id)
            state.messages = []
            st.rerun()
