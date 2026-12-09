"""Vector search over resume pieces, and its use in find_facts and the chat (V7).

Chroma really runs (in memory); OpenAI's embedding model is replaced by a word counter.
"""

import re
from dataclasses import replace

import pytest

from core import search
from core.chat import Chat
from core.facts import find_facts
from core.forms import START
from core.pieces import cut
from core.upload import Uploads
from tests.fakes import FakeAnswerer, FakeSorter
from tests.test_facts import TODAY, job, resume
from tests.test_pieces import SAMPLE

WORDS = ["aws", "ecs", "docker", "django", "mysql", "react", "flask", "b.tech", "jntu", "pytest"]


class WordCounter:
    """A fake embedder: one number per word in WORDS. Counts its calls."""

    def __init__(self):
        self.calls: list[list[str]] = []

    def __call__(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(texts)
        return [self.vector(t) for t in texts]

    @staticmethod
    def vector(text: str) -> list[float]:
        found = re.findall(r"\w+(?:\.\w+)*", text.lower())  # "b.tech" is one word, "ecs." isn't
        return [float(found.count(w)) for w in WORDS] + [0.01]  # never all zeros


@pytest.fixture(autouse=True)
def clean_store():
    search.reset()
    yield
    search.reset()


@pytest.fixture
def fake(monkeypatch) -> WordCounter:
    counter = WordCounter()
    monkeypatch.setattr(search, "embed", counter)
    return counter


def labels(pieces) -> list[str]:
    return [p.label for p in pieces]


# ---------- top_pieces ----------


def test_the_closest_piece_comes_first(fake):
    top = search.top_pieces("s1", "r1", SAMPLE, "Tell me about my AWS ECS work")
    assert len(top) == search.TOP
    assert top[0].label == "Job: Software Engineer, Lakeside Payments"


@pytest.mark.parametrize(
    "question, label",
    [
        ("What did I do with Django?", "Job: Junior Developer, Brightpath Edtech"),
        ("What have I built with React and Flask?", "Project: Expense tracker"),
        ("Where did I get my B.Tech?", "Education"),
    ],
)
def test_the_right_piece_is_in_the_top_3(fake, question, label):
    assert label in labels(search.top_pieces("s1", "r1", SAMPLE, question))


def test_a_resume_is_embedded_once(fake):
    search.top_pieces("s1", "r1", SAMPLE, "AWS?")
    search.top_pieces("s1", "r1", SAMPLE, "Django?")
    assert len(fake.calls) == 3  # the pieces once, then one call per question
    assert len(fake.calls[0]) == len(cut(SAMPLE))
    assert fake.calls[1:] == [["AWS?"], ["Django?"]]


def test_a_short_resume_is_not_searched(fake):
    text = "Jane Doe\n\nI build APIs in Go."
    assert labels(search.top_pieces("s1", "r2", text, "Go?")) == ["Part 1", "Part 2"]
    assert fake.calls == []


def test_at_most_MAX_COLLECTIONS_are_kept(fake, monkeypatch):
    monkeypatch.setattr(search, "MAX_COLLECTIONS", 2)
    for rid in ("ra", "rb", "rc"):
        search.top_pieces("s1", rid, SAMPLE, "AWS?")
    assert search.names() == ["s1-rb", "s1-rc"]
    stored = {c.name for c in search._client().list_collections()}
    assert "s1-ra" not in stored


# ---------- V9: one store per tab, swept after an hour idle ----------


def test_two_sessions_never_share_search_pieces(fake):
    search.top_pieces("tab1", "r1", SAMPLE, "AWS?")
    search.top_pieces("tab2", "r1", SAMPLE, "AWS?")  # the same resume in another tab
    assert search.names("tab1") == ["tab1-r1"] and search.names("tab2") == ["tab2-r1"]
    assert len(fake.calls) == 4  # each tab embedded its own pieces
    search.drop_session("tab1")
    assert search.names() == ["tab2-r1"]
    stored = {c.name for c in search._client().list_collections()}
    assert stored == {"tab2-r1"}


def test_a_session_idle_for_an_hour_loses_its_pieces_on_the_next_search(fake, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(search, "clock", lambda: clock[0])
    search.top_pieces("old", "r1", SAMPLE, "AWS?")
    clock[0] += 30 * 60
    search.top_pieces("busy", "r1", SAMPLE, "AWS?")
    clock[0] += 31 * 60  # "old" has now been idle 61 minutes, "busy" 31
    search.top_pieces("busy", "r1", SAMPLE, "Django?")
    assert search.names() == ["busy-r1"]


def test_an_active_session_keeps_its_pieces(fake, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(search, "clock", lambda: clock[0])
    search.top_pieces("tab", "r1", SAMPLE, "AWS?")
    clock[0] += 50 * 60
    search.touch("tab")  # the user did something (the app calls this on every rerun)
    clock[0] += 50 * 60
    search.top_pieces("other", "r1", SAMPLE, "AWS?")
    assert "tab-r1" in search.names()


def test_drop_forgets_one_resume(fake):
    search.top_pieces("tab", "r1", SAMPLE, "AWS?")
    search.top_pieces("tab", "r2", SAMPLE, "AWS?")
    search.drop("tab", "r1")
    assert search.names() == ["tab-r2"]


def test_the_store_holds_vectors_and_labels_not_resume_text(fake):
    search.top_pieces("s1", "r1", SAMPLE, "AWS?")
    stored = search._client().get_collection("s1-r1").get(include=["documents", "metadatas"])
    assert stored["documents"] == [None] * len(cut(SAMPLE))
    assert {m["label"] for m in stored["metadatas"]} == set(labels(cut(SAMPLE)))


def test_no_key_raises_search_error():
    with pytest.raises(search.SearchError):
        search.top_pieces("s1", "r1", SAMPLE, "AWS?")  # conftest blanks the key


def test_a_broken_embedder_raises_search_error():
    def wrong_size(texts):
        return [[1.0, 0.0]] if len(texts) == 1 else [[1.0, 0.0, 0.0]] * len(texts)

    with pytest.raises(search.SearchError):
        search.top_pieces("s1", "r1", SAMPLE, "AWS?", embedder=wrong_size)


# ---------- find_facts ----------


@pytest.fixture
def up() -> Uploads:
    """The sample resume (7 pieces) and one job."""
    u = Uploads(resume=replace(resume(), text=SAMPLE))
    u._add_job(job(1, ["Python", "Docker"]))
    return u


def test_experience_questions_get_the_top_3_pieces_not_the_whole_resume(fake, up):
    facts = find_facts("experience", None, up, TODAY, "What did I do with Django?")
    assert len(facts.pieces) == 3
    assert "Job: Junior Developer, Brightpath Edtech" in facts.pieces
    assert "Maintained a Django web app and its MySQL database." in facts.text
    assert "parts of the resume that best match the question" in facts.text
    left_out = next(p for p in cut(SAMPLE) if p.label not in facts.pieces)
    assert left_out.text not in facts.text
    assert facts.resume_text == SAMPLE  # proof lines are still checked against all of it


def test_interview_prep_searches_with_the_jobs_skills_too(monkeypatch, up):
    seen = []

    def spy(session_id, resume_id, text, query):
        seen.append(query)
        return cut(text)[:3]

    monkeypatch.setattr(search, "top_pieces", spy)
    facts = find_facts("interview_prep", "j1", up, TODAY, "How do I prepare?")
    assert seen == ["How do I prepare?\nJob: Role 1 at Co 1\nSkills: Python, Docker"]
    assert len(facts.pieces) == 3


@pytest.mark.parametrize("kind, number", [("skill_gaps", "j1"), ("compare_jobs", None)])
def test_other_question_types_do_not_search(fake, up, kind, number):
    facts = find_facts(kind, number, up, TODAY, "anything")
    assert fake.calls == [] and facts.pieces == []
    assert START not in facts.text


def test_if_the_search_fails_the_whole_resume_is_sent(up):
    facts = find_facts("experience", None, up, TODAY, "Django?")  # no key: the search fails
    assert facts.pieces == []
    assert f"{START}\n{SAMPLE}" in facts.text


def test_without_the_question_the_whole_resume_is_sent(fake, up):
    facts = find_facts("experience", None, up, TODAY)
    assert facts.pieces == [] and fake.calls == []
    assert f"{START}\n{SAMPLE}" in facts.text


# ---------- the chat ----------


def test_experience_questions_search_with_the_question_alone(fake, up):
    """Even with one job (which every question then uses), only interview prep adds its skills."""
    facts = find_facts("experience", None, up, TODAY, "Django?")
    assert facts.job_id == "j1"
    assert fake.calls[-1] == ["Django?"]


def test_the_chat_passes_the_question_to_the_search(fake, up):
    answerer = FakeAnswerer()
    chat = Chat(sorter=FakeSorter(default=("experience", None)), answerer=answerer)
    chat.ask("What did I do with Django?", None, up, TODAY)
    facts = answerer.calls[0][2]
    assert "Job: Junior Developer, Brightpath Edtech" in facts.pieces
    assert fake.calls[-1] == ["What did I do with Django?"]
