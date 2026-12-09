"""Drive the real screen (app.py) with Streamlit's test runner: upload files, read what shows."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.chat import OFF_TOPIC, Chat
from core.upload import Uploads
from tests.fakes import FakeAnswerer, FakeFiller, FakeMatcher, FakeSorter
from tests.pdf_maker import make_pdf, make_scanned_pdf
from tests.test_doc_type import JOB_POST, RESUME

APP = str(Path(__file__).parent.parent / "app.py")
TXT = "text/plain"

# Text the fake GPT reads as a recipe, and a resume the word check can't place.
RECIPE = "Banana bread\nIngredients\n3 bananas, 2 cups flour\nMethod\nBake for 60 minutes."
PLAIN_RESUME = "Worked at Acme on data pipelines, 2019 - 2022. Then at Beta, 2022 - present."


def start(
    filler: FakeFiller | None = None,
    matcher: FakeMatcher | None = None,
    sorter: FakeSorter | None = None,
    answerer: FakeAnswerer | None = None,
) -> AppTest:
    at = AppTest.from_file(APP, default_timeout=30)
    at.session_state["uploads"] = Uploads(
        filler=filler or FakeFiller(), matcher=matcher or FakeMatcher()
    )
    at.session_state["chat"] = Chat(
        sorter=sorter or FakeSorter(), answerer=answerer or FakeAnswerer()
    )
    return at.run()


@pytest.fixture
def at() -> AppTest:
    return start()


class Box:
    """One upload box in the upload form (V10). `upload`/`set_value` fill it; `run()` presses
    Analyse, like a user who picks files and then clicks the button."""

    def __init__(self, at: AppTest, key: str):
        self.at = at
        self.widget = next(u for u in at.get("file_uploader") if u.key == key)

    def upload(self, name: str, data: bytes, mime: str = "application/octet-stream") -> "Box":
        self.widget.upload(name, data, mime)
        return self

    def set_value(self, files: list[tuple[str, bytes, str]]) -> "Box":
        self.widget.set_value(files)
        return self

    def run(self) -> AppTest:
        return analyse(self.at)


def analyse(at: AppTest) -> AppTest:
    return next(b for b in at.button if b.label == "Analyse").click().run()


def resume_box(at: AppTest) -> Box:
    return Box(at, "resume_box")


def jobs_box(at: AppTest) -> Box:
    return Box(at, "jobs_box")


def shown(at: AppTest) -> str:
    """All the messages and expander labels on the screen, as one string."""
    parts = [e.value for e in (*at.error, *at.warning)]
    parts += [e.label for e in at.expander]
    return "\n".join(parts)


def jd(n: int) -> tuple[str, bytes, str]:
    return (f"job{n}.txt", f"Job {n}. {JOB_POST}".encode(), TXT)


def test_screen_loads(at):
    assert not at.exception
    assert at.title[0].value == "Career Intelligence Assistant"


def test_resume_text_is_shown(at):
    resume_box(at).upload("cv.pdf", make_pdf(RESUME.splitlines()[:6])).run()
    assert "cv.pdf:" in shown(at) and "words read" in shown(at)


def test_six_job_posts_blocked_and_nothing_read(at):
    jobs_box(at).set_value([jd(i) for i in range(6)]).run()
    assert "Up to 5 job posts. You added 6. Remove 1 to continue." in shown(at)
    assert not at.expander  # nothing was read


def test_scanned_pdf_cant_be_read(at):
    resume_box(at).upload("scan.pdf", make_scanned_pdf()).run()
    assert "scan.pdf: Can't read this file" in shown(at)
    assert not at.exception


def test_resume_in_job_box_is_removed(at):
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    other_cv = RESUME.replace("Jane Doe", "John Smith").encode()
    jobs_box(at).set_value([("other_cv.txt", other_cv, TXT), jd(1)]).run()
    text = shown(at)
    assert "other_cv.txt looks like a resume, not a job post, so it was removed." in text
    assert "job1.txt:" in text and "other_cv.txt:" not in text
    assert not [b for b in at.button if "resume" in b.label.lower() and "use" in b.label.lower()]


def test_job_post_in_resume_box_is_removed(at):
    resume_box(at).upload("software_engineer.txt", JOB_POST.encode(), TXT).run()
    assert "looks like a job post, not a resume, so it was removed." in shown(at)
    assert [b.label for b in at.button] == ["Analyse"]  # no question, nothing to click
    assert not at.subheader  # nothing kept as resume or job post


def test_second_resume_asks_to_replace(at):
    resume_box(at).upload("cv1.txt", RESUME.encode(), TXT).run()
    other = RESUME.replace("Jane Doe", "Jane A. Doe").encode()
    resume_box(at).upload("cv2.txt", other, TXT).run()
    assert "Replace your current resume?" in shown(at)
    next(b for b in at.button if b.label == "Yes, replace").click().run()
    assert "cv2.txt:" in shown(at) and "cv1.txt:" not in shown(at)


# ---------- V2: forms and the GPT type check ----------


def test_resume_form_is_shown(at):
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    text = "\n".join(m.value for m in at.markdown)
    assert "**Skills:** SQL, Python" in text
    assert at.dataframe  # the jobs table


def test_job_form_is_shown(at):
    jobs_box(at).set_value([jd(1)]).run()
    text = "\n".join(m.value for m in at.markdown)
    assert "**Must have:** Python, SQL" in text and "**Years needed:** 3" in text


def test_recipe_as_resume_is_removed():
    at = start(FakeFiller(says={"Banana bread": "other"}))
    resume_box(at).upload("recipe.txt", RECIPE.encode(), TXT).run()
    assert "recipe.txt: this doesn't look like a resume or a job post" in shown(at)
    assert not at.subheader


def test_resume_without_headings_is_kept_when_gpt_says_resume(at):
    resume_box(at).upload("plain.txt", PLAIN_RESUME.encode(), TXT).run()
    assert "Resume" in [h.value for h in at.subheader]


def test_disagreement_asks_is_this_your_resume():
    at = start(FakeFiller(says={"Jane Doe": "job_post"}))  # words say resume, GPT says job post
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    assert "Is this your resume?" in shown(at)
    assert "Resume" not in [h.value for h in at.subheader]
    next(b for b in at.button if b.label == "Yes").click().run()
    assert "Resume" in [h.value for h in at.subheader]


def test_disagreement_no_removes_the_file():
    at = start(FakeFiller(says={"Jane Doe": "other"}))
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    next(b for b in at.button if b.label == "No, remove it").click().run()
    assert "Is this your resume?" not in shown(at)
    assert not at.subheader


# ---------- V3: score cards ----------


def metrics(at: AppTest) -> list[str]:
    return [m.value for m in at.metric]


def test_only_resume_asks_for_a_job_post(at):
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    assert "Add a job post to see your fit." in [i.value for i in at.info]


def test_only_job_posts_asks_for_a_resume(at):
    jobs_box(at).set_value([jd(1)]).run()
    assert "Add your resume to see your fit." in [i.value for i in at.info]


def test_card_shows_score_and_breakdown_that_adds_up():
    # Fake job form: must Python, SQL; nice AWS; 3 years needed. Fake resume: 2019-06 to now.
    at = start(matcher=FakeMatcher({"SQL": "partly", "AWS": "no"}))
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1)]).run()
    assert metrics(at) == ["65.0 / 100"]  # 45 + 0 + 20
    text = "\n".join(m.value for m in at.markdown)
    assert "Must-have skills **45.0 / 60**" in text  # 60 × (1 + 0.5) / 2
    assert "Nice-to-have **0.0 / 20**" in text
    assert "Years **20.0 / 20**" in text
    assert "**Missing:** AWS" in text and "**Partly there:** SQL" in text


class TwoScores(FakeMatcher):
    """First job matched: everything no. Second: everything yes."""

    def match_job(self, resume_text, job_form):
        self.default = "no" if self.calls == 0 else "yes"
        return super().match_job(resume_text, job_form)


def test_best_score_first():
    at = start(matcher=TwoScores())
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1), jd(2)]).run()
    assert metrics(at) == ["100.0 / 100", "20.0 / 100"]


def test_match_error_shows_retry_then_works():
    matcher = FakeMatcher(fail=1)
    at = start(matcher=matcher)
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1)]).run()
    assert "Couldn't match this job. Try again." in shown(at)
    next(b for b in at.button if b.label == "Retry").click().run()
    assert metrics(at) == ["100.0 / 100"]
    assert matcher.calls == 2


def test_rerunning_the_page_does_not_match_again():
    matcher = FakeMatcher()
    at = start(matcher=matcher)
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1)]).run()
    at.run()
    at.run()
    assert matcher.calls == 1


# ---------- V4: chat ----------


def markdown(at: AppTest) -> str:
    return "\n".join(m.value for m in at.markdown)


def ask(at: AppTest, question: str) -> AppTest:
    at.chat_input[0].set_value(question).run()
    return at


def test_chat_is_off_when_nothing_is_uploaded(at):
    assert not at.chat_input
    assert "Upload your resume or a job post to start chatting." in [c.value for c in at.caption]


def test_cards_show_their_fixed_label():
    at = start(matcher=TwoScores())
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1), jd(2)]).run()
    titles = [m.value for m in at.markdown if m.value.startswith("### ")]
    # The same title and company twice: the second gets " (2)". It scored best, so its card
    # is first, but it keeps its label.
    assert titles == ["### Software Engineer at Acme (2)", "### Software Engineer at Acme"]


def test_resume_only_chat_answers_and_fit_still_asks_for_a_job(at):
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    assert "Add a job post to see your fit." in [i.value for i in at.info]
    assert not at.selectbox  # no jobs, no job picker
    ask(at, "Do I know SQL?")
    assert "Here is what I found." in markdown(at)
    assert '- "Data analyst with 5+ years of experience in SQL and Python."' in markdown(at)


def test_gaps_list_is_shown():
    sorter = FakeSorter(default=("skill_gaps", None))
    at = start(matcher=FakeMatcher({"SQL": "partly", "AWS": "no"}), sorter=sorter)
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1)]).run()
    ask(at, "What skills am I missing for Job #1?")
    text = markdown(at)
    assert text.count("**Missing:** AWS") == 2  # the card and the answer
    assert text.count("**Partly there:** SQL") == 2


def test_compare_all_shows_a_table_matching_the_cards():
    at = start(matcher=TwoScores(), sorter=FakeSorter(default=("compare_jobs", None)))
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1), jd(2)]).run()
    ask(at, "Compare all")
    table = next(d.value for d in at.dataframe if "Fit score" in d.value.columns)
    assert list(table["Job"]) == ["Software Engineer at Acme (2)", "Software Engineer at Acme"]
    assert [f"{s:.1f} / 100" for s in table["Fit score"]] == metrics(at)


def test_job_picker_is_sent_with_the_question():
    answerer = FakeAnswerer()
    at = start(sorter=FakeSorter(default=("interview_prep", None)), answerer=answerer)
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    jobs_box(at).set_value([jd(1), jd(2)]).run()
    picker = at.selectbox[0]
    assert picker.options[0] == "Compare all"
    second = at.session_state["uploads"].jobs[1]
    picker.set_value(second.id).run()
    ask(at, "How should I prepare?")
    assert answerer.calls[0][2].job_id == second.id


def test_off_topic_reply_on_screen(at):
    at.session_state["chat"].sorter = FakeSorter(default=("off_topic", None))
    resume_box(at).upload("cv.txt", RESUME.encode(), TXT).run()
    ask(at, "Write me a poem")
    assert OFF_TOPIC in markdown(at)
