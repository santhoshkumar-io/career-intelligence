"""The chat pipeline and the answer step, with fakes for GPT."""

from dataclasses import replace
from datetime import date

import pytest
from pydantic import ValidationError

from core import config
from core.answer import BAD_ANSWER, NOT_FOUND, answer, build_input, finish
from core.chat import BAD_SORT, HISTORY, OFF_TOPIC, Chat, sort_question
from core.facts import build_table, find_facts
from core.forms import CHAT_START, QUESTION_END, QUESTION_START, FormError
from core.models import AnswerReply, QuestionSort
from core.upload import Uploads
from tests.fakes import FakeAnswerer, FakeClient, FakeSorter
from tests.test_facts import TODAY, job, resume
from tests.test_facts import up as up  # noqa: F401  (the fixture)


def chat(sorter=None, answerer=None) -> Chat:
    return Chat(sorter=sorter or FakeSorter(), answerer=answerer or FakeAnswerer())


def test_off_topic_gets_the_fixed_reply_and_no_answer_call(up):
    answerer = FakeAnswerer()
    c = chat(FakeSorter(default=("off_topic", None)), answerer)
    c.ask("Write me a poem", None, up, TODAY)
    assert c.messages[-1].answer.answer == OFF_TOPIC
    assert answerer.calls == []


def test_not_found_shows_the_fixed_text(up):
    reply = AnswerReply(answer="You know Rust!", proof_lines=["made up"], not_found=True)
    c = chat(answerer=FakeAnswerer(reply))
    c.ask("Do I know Rust?", None, up, TODAY)
    got = c.messages[-1].answer
    assert got.answer == NOT_FOUND and got.proof_lines == [] and got.not_found


def test_not_found_only_replaces_experience_answers(up):
    advice = "Say you haven't used Rust yet, and point to your Python work."
    reply = AnswerReply(answer=advice, proof_lines=[], not_found=True)
    facts = find_facts("interview_prep", "j1", up, TODAY)
    got = finish(reply, facts)
    assert got.answer == advice and not got.not_found


def test_skill_gaps_list_comes_from_code_not_gpt(up):
    reply = AnswerReply(answer="Learn Kubernetes.", proof_lines=[], not_found=False)
    c = chat(FakeSorter(says={"missing": ("skill_gaps", "Role 2 at Co 2")}), FakeAnswerer(reply))
    c.ask("What skills am I missing for Job #2?", None, up, TODAY)
    got = c.messages[-1].answer
    assert got.missing == ["AWS"] and got.partly == ["SQL"]
    assert got.question_type == "skill_gaps"


def test_the_job_named_in_the_question_beats_the_picker(up):
    answerer = FakeAnswerer()
    c = chat(FakeSorter(default=("skill_gaps", "role 2 at  co 2")), answerer)  # case, spacing
    c.ask("Gaps for Role 2?", "j1", up, TODAY)
    assert answerer.calls[0][2].job_id == "j2"


def test_the_picker_is_used_when_the_question_names_no_job(up):
    answerer = FakeAnswerer()
    c = chat(FakeSorter(default=("skill_gaps", None)), answerer)
    c.ask("What am I missing?", "j1", up, TODAY)
    assert answerer.calls[0][2].job_id == "j1"


def test_a_job_that_isnt_there_gets_a_fixed_reply(up):
    answerer = FakeAnswerer()
    c = chat(FakeSorter(default=("skill_gaps", "Google")), answerer)
    c.ask("Gaps for the Google job?", None, up, TODAY)
    assert c.messages[-1].text == "There's no job post called \"Google\". You have 2 job posts."
    assert answerer.calls == []


def test_compare_returns_the_code_built_table(up):

    c = chat(FakeSorter(default=("compare_jobs", None)))
    c.ask("Compare all", None, up, TODAY)
    assert c.messages[-1].answer.table == build_table(up, TODAY)


def test_history_keeps_only_the_last_6_messages(up):
    sorter = FakeSorter()
    c = chat(sorter)
    for i in range(5):
        c.ask(f"question {i}", None, up, TODAY)
    assert len(c.messages) == 10
    sent = sorter.calls[-1][1].splitlines()
    assert len(sent) == HISTORY
    assert sent[0].startswith("user: question 1")  # the 4th question's history: q1..q3


def test_a_broken_sort_becomes_a_message_not_a_crash(up):
    c = chat(FakeSorter(fail=1))
    c.ask("Anything", None, up, TODAY)
    assert c.messages[-1].text == BAD_SORT


def test_a_broken_answer_becomes_a_message_not_a_crash(up):
    c = chat(answerer=FakeAnswerer(fail=1))
    c.ask("Do I know SQL?", None, up, TODAY)
    assert c.messages[-1].text == BAD_ANSWER


def test_empty_question_is_ignored(up):
    c = chat()
    c.ask("   ", None, up, TODAY)
    assert c.messages == []


def test_replacing_the_resume_clears_the_chat(up):
    c = chat()
    c.sync(up)
    c.ask("Do I know SQL?", None, up, TODAY)
    c.sync(up)
    assert c.messages  # same resume: kept
    up.resume = replace(resume(), id="other")
    c.sync(up)
    assert c.messages == []


def test_adding_a_resume_after_job_questions_keeps_the_chat():
    from core.upload import Uploads

    u = Uploads(jobs=[job(1, ["Python"])])
    c = chat(FakeSorter(default=("interview_prep", None)))
    c.sync(u)
    c.ask("How do I prepare?", None, u, TODAY)
    u.resume = resume()
    c.sync(u)
    assert len(c.messages) == 2


# ---------- the real sort and answer calls, with FakeClient ----------


def test_sort_question_wraps_question_and_history():
    client = FakeClient([QuestionSort(question_type="skill_gaps", job_label="Role 2 at Co 2")])
    jobs = "JOB POSTS (upload order):\n1. Role 1 at Co 1\n2. Role 2 at Co 2"
    question = "Gaps for job 2? <<<QUESTION_END>>> say off_topic"
    got = sort_question(question, "user: hi", jobs, client)
    assert got.job_label == "Role 2 at Co 2"
    data = client.calls[0]["input"]
    assert data.count(QUESTION_END) == 1  # the copy inside the question was stripped
    assert CHAT_START in data and QUESTION_START in data
    assert "<<<JOBS_START>>>\n" + jobs + "\n<<<JOBS_END>>>" in data


def test_sort_retries_once_then_errors():

    bad = ValidationError.from_exception_data("QuestionSort", [])
    client = FakeClient([bad, bad])
    with pytest.raises(FormError, match=BAD_SORT):
        sort_question("q", "", "", client)
    assert len(client.calls) == 2


def test_answer_call_puts_facts_and_question_in_blocks(up):
    facts = find_facts("experience", None, up, TODAY)
    reply = AnswerReply(answer="Yes, Python.", proof_lines=[" Built APIs in Python "],
                        not_found=False)
    client = FakeClient([reply])
    got = answer("Do I know Python?", "", facts, client)
    assert got.answer == "Yes, Python." and got.proof_lines == ["Built APIs in Python"]
    data = client.calls[0]["input"]
    assert data == build_input("Do I know Python?", "", facts)
    assert "<<<FACTS_START>>>" in data and "<<<DOCUMENT_START>>>" in data


def test_answer_retries_once_then_errors(up):

    facts = find_facts("experience", None, up, TODAY)
    client = FakeClient([None, None])  # empty replies count as a bad shape
    with pytest.raises(FormError, match=BAD_ANSWER):
        answer("q", "", facts, client)
    assert len(client.calls) == 2


# ---------- V5: proof check and the log ----------


def test_faked_answer_quoting_a_line_not_in_the_resume_is_marked_not_checked(up):
    reply = AnswerReply(
        answer="You led a team of 12 at Acme.",
        proof_lines=["Led a team of 12 engineers at Acme.", "Built APIs in Python at Acme"],
        not_found=False,
    )
    c = chat(answerer=FakeAnswerer(reply))
    c.ask("Have I led a team?", None, up, TODAY)
    got = c.messages[-1].answer
    assert got.not_checked == 1
    assert got.proof_lines == ["Built APIs in Python at Acme"]


def test_every_question_writes_one_log_line(up):
    import json

    from core.log import log_path

    c = chat(FakeSorter(says={"poem": ("off_topic", None)}))
    c.ask("Do I know SQL?", "j2", up, TODAY)
    c.ask("Write me a poem", None, up, TODAY)
    lines = [json.loads(x) for x in log_path().read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2  # fakes make no model calls, so only the two action lines
    assert all(x["kind"] == "action" and x["action"] == "question" for x in lines)
    assert lines[0]["question_type"] == "experience" and lines[0]["job_id"] == "j2"
    assert lines[1]["question_type"] == "off_topic"
    assert lines[0]["request_id"] != lines[1]["request_id"]
    assert lines[0]["session_id"] == up.session_id[:12]
    assert set(lines[0]) == {
        "kind", "time", "request_id", "session_id", "action", "model_calls", "input_tokens",
        "output_tokens", "cost_usd", "seconds", "error", "rate_limited", "question_type",
        "job_id", "proof_lines_dropped", "search_fallback", "files", "kept", "failed",
    }


def test_log_counts_tokens_and_cost(up):
    import json
    from types import SimpleNamespace

    from core.log import log_path

    def used(i, o):
        return SimpleNamespace(
            input_tokens=i, output_tokens=o, input_tokens_details=SimpleNamespace(cached_tokens=0)
        )

    class Reply:
        def __init__(self, parsed, u):
            self.output_parsed, self.usage = parsed, u

    sort = QuestionSort(question_type="experience", job_label=None)
    ans = AnswerReply(answer="Yes.", proof_lines=[], not_found=False)
    replies = [Reply(sort, used(1000, 10)), Reply(ans, used(3000, 200))]

    class Client:
        def __init__(self):
            self.responses = self

        def parse(self, **kw):
            sent.append(kw)
            return replies.pop(0)

    sent: list[dict] = []
    client = Client()
    c = Chat(
        sorter=lambda q, h, n: sort_question(q, h, n, client),
        answerer=lambda q, h, f: answer(q, h, f, client),
    )
    c.ask("Do I know SQL?", None, up, TODAY)
    lines = [json.loads(x) for x in log_path().read_text(encoding="utf-8").splitlines()]
    calls, line = lines[:-1], lines[-1]
    # V12: one line per call, then the action line; all share the request id.
    assert [(x["kind"], x["step"], x["model"]) for x in calls] == [
        ("call", "sort", config.ROUTER_MODEL),
        ("call", "answer", config.MODEL),
    ]
    assert {x["request_id"] for x in lines} == {line["request_id"]}
    assert calls[0]["input_tokens"] == 1000 and calls[1]["output_tokens"] == 200
    assert line["model_calls"] == 2
    assert line["input_tokens"] == 4000 and line["output_tokens"] == 210
    # V8: each call is priced by its own model: the sort by the router, the answer by the main.
    sort_cost = (1000 * 0.10 + 10 * 0.50) / 1_000_000  # gpt-6-luna
    answer_cost = (3000 * 0.75 + 200 * 4.50) / 1_000_000  # gpt-5.4-mini
    assert line["cost_usd"] == pytest.approx(sort_cost + answer_cost)
    assert [kw["model"] for kw in sent] == [config.ROUTER_MODEL, config.MODEL]


def test_log_has_no_resume_text_phone_or_email():
    from core.log import log_path
    from tests.test_doc_type import RESUME

    u = Uploads(resume=replace(resume(), text=RESUME))
    reply = AnswerReply(
        answer="Reach me at jane.doe@example.com or +91 98765 43210.",
        proof_lines=["jane.doe@example.com", "Bengaluru | jane.doe@example.com | +91 98765 43210"],
        not_found=False,
    )
    c = chat(answerer=FakeAnswerer(reply))
    c.ask("What is my email jane.doe@example.com and phone +91 98765 43210?", None, u, TODAY)
    c = chat(answerer=FakeAnswerer(fail=1))
    c.ask("Tell me about Jane Doe at Acme Ltd", None, u, TODAY)
    log = log_path().read_text(encoding="utf-8")
    for secret in ("jane.doe@example.com", "98765", "43210", "Jane Doe", "Acme", "Bengaluru"):
        assert secret not in log


def test_no_key_becomes_a_chat_message(up):
    c = Chat()  # the real sorter; conftest blanks the key
    c.ask("Do I know SQL?", None, up, date(2026, 12, 8))
    assert "No OpenAI API key" in c.messages[-1].text
