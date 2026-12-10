"""V11: the streamed answer. The extractor, the finish after a stream, and the fallbacks."""

import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from core import config
from core.answer import BAD_ANSWER, AnswerStream, stream_answer
from core.chat import Chat
from core.facts import find_facts
from core.models import Answer, AnswerReply
from core.stream import AnswerText
from core.upload import Uploads
from tests.fakes import FakeSorter
from tests.test_doc_type import RESUME
from tests.test_facts import TODAY, resume

GOOD_LINE = "Data analyst with 5+ years of experience in SQL and Python."


def feed_all(chunks: list[str]) -> tuple[list[str], AnswerText]:
    t = AnswerText()
    return [t.feed(c) for c in chunks], t


# ---------- The extractor ----------


def test_text_grows_chunk_by_chunk():
    pieces, t = feed_all(['{"ans', 'wer": "Yes', ", you ", 'know SQL."', ', "proof_lines": []}'])
    assert pieces == ["", "Yes", ", you ", "know SQL.", ""]
    assert t.text == "Yes, you know SQL." and t.done


def test_escaped_quote_and_backslash():
    _, t = feed_all(['{"answer": "She said \\"hi\\" \\\\ ok"}'])
    assert t.text == 'She said "hi" \\ ok'


def test_cut_inside_an_escape_waits_for_the_next_chunk():
    pieces, t = feed_all(['{"answer": "a\\', 'nb \\"c', '\\"", "x": 1}'])
    assert pieces == ["a", "\nb \"c", '"']
    assert t.text == 'a\nb "c"'


def test_cut_inside_a_unicode_escape():
    pieces, t = feed_all(['{"answer": "caf\\u00', "e9 ok", '"}'])
    assert pieces == ["caf", "é ok", ""]
    assert t.text == "café ok"


def test_surrogate_pair_split_across_chunks():
    _, t = feed_all(['{"answer": "hi \\ud83d', '\\ude00!"}'])
    assert t.text == "hi \U0001f600!"


def test_every_split_point_gives_the_same_text():
    whole = '{"answer": "Line\\none \\"q\\" caf\\u00e9 \\ud83d\\ude00 end", "not_found": false}'
    want = json.loads(whole)["answer"]
    for cut in range(len(whole)):
        pieces, t = feed_all([whole[:cut], whole[cut:]])
        assert "".join(pieces) == want == t.text, cut
    # and one character at a time
    pieces, t = feed_all(list(whole))
    assert "".join(pieces) == want


def test_text_after_the_closing_quote_is_ignored():
    _, t = feed_all(['{"answer": "done", "proof_lines": ["\\"answer\\": \\"no\\""]}'])
    assert t.text == "done"


def test_answer_is_the_first_field_of_the_reply_form():
    # The stream shows words only once "answer" starts, so it must come first.
    assert list(AnswerReply.model_json_schema()["properties"])[0] == "answer"


# ---------- A fake streaming client ----------


class Stream:
    def __init__(self, chunks, parsed, fail=None):
        self.chunks, self.parsed, self.fail = chunks, parsed, fail

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        yield SimpleNamespace(type="response.created")
        for c in self.chunks:
            yield SimpleNamespace(type="response.output_text.delta", delta=c)

    def get_final_response(self):
        if self.fail:
            raise self.fail
        cached = SimpleNamespace(cached_tokens=0)
        usage = SimpleNamespace(input_tokens=3000, output_tokens=200, input_tokens_details=cached)
        return SimpleNamespace(output_parsed=self.parsed, usage=usage)


class StreamClient:
    """`responses.stream(...)` gives the queued streams; `responses.parse(...)` the queued
    non-streamed replies."""

    def __init__(self, streams, parsed=()):
        self.responses = self
        self.streams, self.parsed = list(streams), list(parsed)
        self.sent: list[tuple[str, dict]] = []

    def stream(self, **kw):
        self.sent.append(("stream", kw))
        return self.streams.pop(0)

    def parse(self, **kw):
        self.sent.append(("parse", kw))
        reply = self.parsed.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(output_parsed=reply, usage=None)


def chunks_of(reply: AnswerReply, size: int = 7) -> list[str]:
    raw = reply.model_dump_json()
    return [raw[i : i + size] for i in range(0, len(raw), size)]


@pytest.fixture
def uploads():
    return Uploads(resume=replace(resume(), text=RESUME))


def facts_for(uploads):
    return find_facts("experience", None, uploads, TODAY, "Do I know SQL?")


def test_after_a_stream_proof_lines_are_checked_and_dropped_lines_counted(uploads):
    reply = AnswerReply(
        answer='Yes, you know "SQL".',
        proof_lines=[GOOD_LINE, "Led a team of 40 at Google."],  # the second isn't in the resume
        not_found=False,
    )
    client = StreamClient([Stream(chunks_of(reply), reply)])
    s = stream_answer("Do I know SQL?", "", facts_for(uploads), client)
    shown = "".join(s)
    assert shown == 'Yes, you know "SQL".'
    assert s.result.proof_lines == [GOOD_LINE]
    assert s.result.not_checked == 1
    assert [k for k, _ in client.sent] == ["stream"]
    assert client.sent[0][1]["model"] == config.MODEL
    assert client.sent[0][1]["text_format"] is AnswerReply


def test_a_bad_shape_is_tried_once_more_without_streaming(uploads):
    good = AnswerReply(answer="Yes.", proof_lines=[GOOD_LINE], not_found=False)
    client = StreamClient([Stream(['{"answer": "Ye'], None, fail=ValueError("bad json"))], [good])
    s = stream_answer("Do I know SQL?", "", facts_for(uploads), client)
    list(s)
    assert [k for k, _ in client.sent] == ["stream", "parse"]
    assert s.result.answer == "Yes." and s.result.error is None


def test_two_bad_shapes_give_the_plain_message(uploads):
    from pydantic import ValidationError

    try:
        AnswerReply.model_validate({})
    except ValidationError as e:
        bad = e
    client = StreamClient([Stream([], None, fail=ValueError("bad"))], [bad, bad])
    s = AnswerStream("Do I know SQL?", "", facts_for(uploads), client)
    list(s)
    assert s.result.answer == BAD_ANSWER and s.result.error == BAD_ANSWER


def test_openai_down_gives_a_plain_message_not_a_crash(uploads):
    import httpx
    import openai

    req = httpx.Request("POST", "https://api.openai.com/v1/responses")
    down = openai.APIConnectionError(request=req)
    client = StreamClient([Stream(["x"], None, fail=down)])
    s = stream_answer("Do I know SQL?", "", facts_for(uploads), client)
    list(s)
    assert s.result.error and "OpenAI" in s.result.answer


def test_not_found_replaces_the_streamed_text(uploads):
    reply = AnswerReply(answer="Rust isn't shown.", proof_lines=[], not_found=True)
    client = StreamClient([Stream(chunks_of(reply), reply)])
    s = stream_answer("Do I know Rust?", "", facts_for(uploads), client)
    list(s)
    from core.answer import NOT_FOUND

    assert s.result.answer == NOT_FOUND and s.result.not_found


# ---------- The chat with a streamed answer ----------


def test_chat_streams_then_saves_the_finished_answer_and_logs_once(uploads):
    from core.log import log_path

    reply = AnswerReply(answer="Yes, SQL.", proof_lines=[GOOD_LINE, "Not there."], not_found=False)
    client = StreamClient([Stream(chunks_of(reply, 3), reply)])
    c = Chat(
        sorter=FakeSorter(default=("experience", None)),
        answerer=lambda q, h, f: stream_answer(q, h, f, client),
    )
    pieces = list(c.ask_stream("Do I know SQL?", None, uploads, TODAY))
    assert len(pieces) > 1 and "".join(pieces) == "Yes, SQL."
    got = c.messages[-1].answer
    assert got.proof_lines == [GOOD_LINE] and got.not_checked == 1
    lines = [json.loads(x) for x in log_path().read_text(encoding="utf-8").splitlines()]
    calls = [x for x in lines if x["kind"] == "call"]
    actions = [x for x in lines if x["kind"] == "action"]
    assert len(actions) == 1 and actions[0]["proof_lines_dropped"] == 1
    assert actions[0]["output_tokens"] == 200  # the streamed call's usage was counted
    assert [(x["step"], x["output_tokens"], x["tries"]) for x in calls] == [("answer", 200, 1)]


def test_a_fixed_reply_comes_in_one_piece(uploads):
    from core.chat import OFF_TOPIC

    c = Chat(sorter=FakeSorter(default=("off_topic", None)), answerer=None)
    assert list(c.ask_stream("Write a poem", None, uploads, TODAY)) == [OFF_TOPIC]
    assert c.messages[-1].answer.answer == OFF_TOPIC


def test_the_default_answerer_streams():
    from core import answer as answer_step

    assert Chat().answerer is answer_step.stream_answer


def test_no_unsafe_html_anywhere():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    python = [*(root / "api").rglob("*.py"), *(root / "core").glob("*.py")]
    assert not [f for f in python if "unsafe_allow_html" in f.read_text(encoding="utf-8")]
    # The screen: React escapes text; raw HTML is never set (an ESLint rule bans it too).
    screen = [*(root / "web" / "src").rglob("*.tsx"), *(root / "web" / "src").rglob("*.ts")]
    assert screen
    assert not [f for f in screen if "dangerouslySetInnerHTML" in f.read_text(encoding="utf-8")]


# ---------- The question is embedded beside the sort ----------


def test_the_question_is_embedded_while_it_is_sorted_and_used_once(monkeypatch):
    import threading

    from core import search

    calls: list[list[str]] = []
    sorting = threading.Event()

    def fake_embed(texts):
        calls.append(texts)
        return [[float(len(t)), 1.0, 0.5] for t in texts]

    monkeypatch.setattr(search, "embed", fake_embed)
    long_resume = "\n\n".join(f"Project {i}\nBuilt thing number {i} with Python." for i in range(8))
    up = Uploads(resume=replace(resume(), text=long_resume))
    assert search.needs_search(up.resume.text)

    class Sorter(FakeSorter):
        def __call__(self, question, history, jobs):
            sorting.set()
            # By the time the sorter runs, the question's embedding has already been started.
            assert any(q == [question] for q in calls) or search._prefetched
            return super().__call__(question, history, jobs)

    c = Chat(
        sorter=Sorter(default=("experience", None)), answerer=lambda q, h, f: Answer(answer="ok")
    )
    c.reply("Do I know Python?", None, up, TODAY)
    assert sorting.is_set()
    question_calls = [t for t in calls if t == ["Do I know Python?"]]
    assert len(question_calls) == 1  # prefetched, then reused by the search: one call
    assert "Do I know Python?" not in search._prefetched


def test_a_prefetch_from_another_embedder_is_not_used(monkeypatch):
    from core import search

    monkeypatch.setattr(search, "embed", lambda texts: [[9.0, 9.0, 9.0] for _ in texts])
    search.prefetch("q")
    used: list = []
    vec = search._query_vector("q", lambda texts: used.append(texts) or [[1.0, 1.0, 1.0]])
    assert vec == [[1.0, 1.0, 1.0]] and used == [["q"]]
