import pytest


@pytest.fixture(autouse=True)
def no_real_gpt(request, monkeypatch):
    """No test reaches OpenAI by accident: the key is blanked unless the test is marked live."""
    if request.node.get_closest_marker("live") is None:
        monkeypatch.setenv("OPENAI_API_KEY", "")
