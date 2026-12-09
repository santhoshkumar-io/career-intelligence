"""V9: jobs have fixed labels, not upload-order numbers (decision 0011)."""

from core.chat import Chat, job_lists
from core.facts import REMOVED
from core.models import JobForm
from core.upload import KeptFile, Upload, Uploads
from tests.fakes import FakeAnswerer, FakeFiller, FakeSorter
from tests.test_doc_type import JOB_POST
from tests.test_facts import TODAY, job, resume


def kept(i: int, title: str | None, company: str | None) -> KeptFile:
    form = JobForm(
        document_type="job_post",
        type_reason="j",
        title=title,
        company=company,
        must_have=["Python"],
        nice_to_have=[],
        years_needed=None,
        duties=[],
    )
    return KeptFile(f"post{i}.txt", f"id{i}", "text", form)


def labels(up: Uploads) -> list[str]:
    return [j.label for j in up.jobs]


def test_the_label_is_title_at_company_or_title_or_file_name():
    up = Uploads()
    up._add_job(kept(1, "Backend Engineer", "Acme"))
    up._add_job(kept(2, "Data Engineer", None))
    up._add_job(kept(3, None, "Acme"))
    assert labels(up) == ["Backend Engineer at Acme", "Data Engineer", "post3.txt"]


def test_same_title_and_company_get_distinct_labels_in_upload_order():
    up = Uploads(filler=FakeFiller())  # the fake fills every job as "Software Engineer at Acme"
    up.offer_jobs([Upload(f"job{i}.txt", f"Job {i}. {JOB_POST}".encode()) for i in range(3)])
    assert labels(up) == [
        "Software Engineer at Acme",
        "Software Engineer at Acme (2)",
        "Software Engineer at Acme (3)",
    ]


def test_labels_dont_change_when_another_job_is_removed():
    up = Uploads(filler=FakeFiller())
    up.offer_jobs([Upload(f"job{i}.txt", f"Job {i}. {JOB_POST}".encode()) for i in range(3)])
    before = {j.id: j.label for j in up.jobs}
    up.remove_job(up.jobs[0].id)
    assert all(j.label == before[j.id] for j in up.jobs)
    assert labels(up) == ["Software Engineer at Acme (2)", "Software Engineer at Acme (3)"]
    # a new copy takes the first free label, and still doesn't rename the others
    up.offer_jobs([Upload("job9.txt", f"Job 9. {JOB_POST}".encode())])
    assert labels(up) == [
        "Software Engineer at Acme (2)",
        "Software Engineer at Acme (3)",
        "Software Engineer at Acme",
    ]


def test_removed_jobs_are_remembered_with_their_label():
    up = Uploads()
    up._add_job(kept(1, "Backend Engineer", "Acme"))
    up.remove_job("id1")
    assert [(r.id, r.label) for r in up.removed] == [("id1", "Backend Engineer at Acme")]
    up._add_job(kept(1, "Backend Engineer", "Acme"))  # the same file again: it's back
    assert up.removed == []


# ---------- The chat and removed jobs ----------


def two_jobs() -> Uploads:
    up = Uploads(resume=resume())
    up._add_job(kept(1, "Backend Engineer", "Acme"))
    up._add_job(job(2, ["Python"]))
    return up


def test_asking_about_a_removed_job_makes_no_model_call():
    up = two_jobs()
    sorter, answerer = FakeSorter(), FakeAnswerer()
    chat = Chat(sorter=sorter, answerer=answerer)
    up.remove_job("id1")
    chat.ask("What am I missing for Backend Engineer at Acme?", None, up, TODAY)
    assert chat.messages[-1].text == (
        "That job post (Backend Engineer at Acme) was removed, so I can't answer about it."
    )
    assert sorter.calls == [] and answerer.calls == []  # no model call at all


def test_a_removed_job_named_loosely_is_caught_from_the_sorters_label():
    up = two_jobs()
    up.remove_job("id1")
    answerer = FakeAnswerer()
    sorter = FakeSorter(default=("skill_gaps", "backend engineer at acme"))
    chat = Chat(sorter=sorter, answerer=answerer)
    chat.ask("Gaps for the Acme backend role?", None, up, TODAY)
    assert chat.messages[-1].text == REMOVED.format(label="Backend Engineer at Acme")
    assert answerer.calls == []


def test_the_sorter_gets_current_and_removed_job_names():
    up = two_jobs()
    up.remove_job("id1")
    assert job_lists(up) == (
        "JOB POSTS (upload order):\n1. Role 2 at Co 2\nREMOVED JOB POSTS:\n"
        "- Backend Engineer at Acme"
    )


def test_the_history_says_which_jobs_were_removed():
    up = two_jobs()
    sorter, answerer = FakeSorter(), FakeAnswerer()
    chat = Chat(sorter=sorter, answerer=answerer)
    chat.ask("Do I know SQL?", None, up, TODAY)
    up.remove_job("id1")
    chat.ask("Do I know Python?", None, up, TODAY)
    note = "These job posts were removed; do not use them: Backend Engineer at Acme."
    assert sorter.calls[-1][1].splitlines()[0] == note
    assert answerer.calls[-1][1].splitlines()[0] == note
    assert note not in sorter.calls[0][1]


def test_removing_a_job_keeps_the_chat_and_adds_a_note():
    up = two_jobs()
    chat = Chat(sorter=FakeSorter(), answerer=FakeAnswerer())
    chat.sync(up)
    chat.ask("Do I know SQL?", None, up, TODAY)
    up.remove_job("id1")
    chat.sync(up)
    assert len(chat.messages) == 3
    assert chat.messages[-1].text == "Backend Engineer at Acme was removed."
    assert chat.messages[-1].note
    chat.sync(up)  # a rerun doesn't add it twice
    assert len(chat.messages) == 3


def test_adding_a_job_keeps_the_chat():
    up = two_jobs()
    chat = Chat(sorter=FakeSorter(), answerer=FakeAnswerer())
    chat.sync(up)
    chat.ask("Do I know SQL?", None, up, TODAY)
    up._add_job(kept(3, "QA", "Beta"))
    chat.sync(up)
    assert len(chat.messages) == 2


def test_a_new_resume_clears_the_chat():
    from dataclasses import replace

    up = two_jobs()
    chat = Chat(sorter=FakeSorter(), answerer=FakeAnswerer())
    chat.sync(up)
    chat.ask("Do I know SQL?", None, up, TODAY)
    up.resume = replace(up.resume, id="new")
    chat.sync(up)
    assert chat.messages == []
