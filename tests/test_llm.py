"""V8: one shared OpenAI setup, the router model, time limits and retries.

The network is faked with an httpx2 MockTransport, so the real SDK retry code runs but nothing
leaves the machine. The SDK's backoff sleep is patched out to keep the tests fast.
"""

import asyncio
import json
import re
from pathlib import Path

import httpx2
import openai
import pytest

from core import config, llm, search
from core.chat import HISTORY, SORT_CHARS, Chat, Message, sort_question
from core.forms import BAD_KEY, FormError, ask, fill_job
from core.models import QuestionSort
from tests.fakes import FakeClient

ROOT = Path(__file__).parent.parent

EMBEDDING = {
    "object": "list",
    "data": [{"object": "embedding", "index": 0, "embedding": [0.1, 0.2]}],
    "model": "text-embedding-3-small",
    "usage": {"prompt_tokens": 1, "total_tokens": 1},
}


@pytest.fixture
def network(monkeypatch):
    """A fake key, no backoff sleeps, and a fake network that records every request.
    Set `network.answer` to a function (request -> httpx2.Response, or raise)."""

    class Net:
        requests: list = []
        answer = None

        def handle(self, request):
            self.requests.append(request)
            return self.answer(request)

        async def handle_async(self, request):
            return self.handle(request)

    net = Net()
    net.requests = []
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr("openai._base_client.time.sleep", lambda s: None)

    async def no_sleep(s):
        return None

    monkeypatch.setattr("openai._base_client.anyio.sleep", no_sleep)
    llm.use_transport(httpx2.MockTransport(net.handle), httpx2.MockTransport(net.handle_async))
    yield net
    llm.use_transport()


def timeout(request):
    raise httpx2.ReadTimeout("timed out", request=request)


# ---------- Which model each call uses ----------


def test_the_sorter_uses_the_router_model_with_no_reasoning():
    client = FakeClient([QuestionSort(question_type="experience", job_label=None)])
    sort_question("Do I know SQL?", "", "", client)
    sent = client.calls[0]
    assert sent["model"] == config.ROUTER_MODEL
    assert sent["reasoning"] == {"effort": config.ROUTER_EFFORT}


def test_forms_use_the_main_model():
    from tests.test_forms import GOOD_JOB as JOB_FORM

    client = FakeClient([JOB_FORM])
    fill_job("We are looking for a Python developer.", client)
    assert client.calls[0]["model"] == config.MODEL
    assert "reasoning" not in client.calls[0]


def test_the_models_can_be_set_from_the_environment(monkeypatch):
    import importlib

    monkeypatch.setenv("OPENAI_MODEL", "main-x")
    monkeypatch.setenv("OPENAI_ROUTER_MODEL", "router-x")
    monkeypatch.setenv("OPENAI_EMBED_MODEL", "embed-x")
    try:
        importlib.reload(config)
        assert (config.MODEL, config.ROUTER_MODEL, config.EMBED_MODEL) == (
            "main-x",
            "router-x",
            "embed-x",
        )
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_the_router_input_is_small_and_ends_with_the_question():
    client = FakeClient([QuestionSort(question_type="experience", job_label=None)])
    chat = Chat()
    for i in range(10):
        chat.messages.append(Message("user", f"q{i} " + "word " * 200))
    history = chat.short_history()
    lines = history.splitlines()
    assert len(lines) == HISTORY
    assert all(len(line) <= len("assistant: ") + SORT_CHARS for line in lines)
    sort_question("Which job fits best?", history, "", client)
    data = client.calls[0]["input"]
    assert data.rstrip().endswith("Which job fits best?\n<<<QUESTION_END>>>")
    assert len(data) < (SORT_CHARS + 20) * HISTORY + 500


# ---------- Retries and time limits, on the real SDK with a fake network ----------


def test_every_call_has_a_30_second_limit(network):
    assert config.TIMEOUT == 30
    assert llm.client("upload").timeout == 30
    assert llm.client("chat").timeout == 30


def test_an_upload_call_that_times_out_is_retried_2_times(network):
    network.answer = timeout
    with pytest.raises(FormError, match="Couldn't reach OpenAI"):
        fill_job("We are looking for a Python developer.")
    assert len(network.requests) == 1 + 2


def test_a_chat_call_that_times_out_is_retried_1_time(network):
    network.answer = timeout
    with pytest.raises(FormError):
        sort_question("Do I know SQL?", "", "")
    assert len(network.requests) == 1 + 1


def test_a_server_error_is_retried_too(network):
    network.answer = lambda r: httpx2.Response(503, json={"error": {"message": "busy"}})
    with pytest.raises(FormError, match="OpenAI returned an error"):
        fill_job("We are looking for a Python developer.")
    assert len(network.requests) == 3


def test_a_refused_key_is_not_retried(network):
    network.answer = lambda r: httpx2.Response(401, json={"error": {"message": "bad key"}})
    with pytest.raises(FormError, match=re.escape(BAD_KEY)):
        fill_job("We are looking for a Python developer.")
    assert len(network.requests) == 1


def test_embeddings_retry_2_times_then_the_search_falls_back(network):
    network.answer = timeout
    with pytest.raises(search.SearchError):
        search.embed(["a piece"])
    assert len(network.requests) == 3


def test_embeddings_use_the_embedding_model(network):
    network.answer = lambda r: httpx2.Response(200, json=EMBEDDING)
    assert search.embed(["a piece"]) == [[0.1, 0.2]]
    assert json.loads(network.requests[0].content)["model"] == config.EMBED_MODEL


def test_the_sync_client_is_built_once(network):
    assert llm.client("upload")._client is llm.client("chat")._client  # one connection pool


def test_no_key_is_a_plain_message():
    with pytest.raises(FormError, match="No OpenAI API key"):
        ask("sort", "x", QuestionSort)


# ---------- The async client (V10 uses it) ----------


def test_the_async_client_works_across_separate_event_loops(network):
    network.answer = lambda r: httpx2.Response(200, json=EMBEDDING)

    async def one_call():
        client = llm.async_client("upload")
        reply = await client.embeddings.create(model=config.EMBED_MODEL, input=["x"])
        await llm.close_async()
        return reply.data[0].embedding

    assert asyncio.run(one_call()) == [0.1, 0.2]
    assert asyncio.run(one_call()) == [0.1, 0.2]  # a new loop gets its own client


def test_an_async_upload_call_retries_2_times(network):
    network.answer = timeout

    async def one_call():
        try:
            await llm.async_client("upload").embeddings.create(model="m", input=["x"])
        finally:
            await llm.close_async()

    with pytest.raises(openai.APITimeoutError):
        asyncio.run(one_call())
    assert len(network.requests) == 3


# ---------- One place builds clients ----------


def test_only_core_llm_builds_an_openai_client():
    builds = re.compile(r"\bOpenAI\(|AsyncOpenAI\(")
    found = [
        str(path.relative_to(ROOT))
        for path in sorted([*(ROOT / "api").rglob("*.py"), *(ROOT / "core").glob("*.py")])
        if builds.search(path.read_text(encoding="utf-8"))
    ]
    assert found == [str(Path("core/llm.py"))]
