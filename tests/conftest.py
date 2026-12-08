import pytest

from core import config


@pytest.fixture(autouse=True)
def no_real_gpt(request, monkeypatch):
    """No test reaches OpenAI by accident: the key is blanked unless the test is marked live."""
    if request.node.get_closest_marker("live") is None:
        monkeypatch.setenv("OPENAI_API_KEY", "")


@pytest.fixture(autouse=True)
def log_to_temp(tmp_path, monkeypatch):
    """Tests write the question log to a temp folder, never to the real logs/."""
    monkeypatch.setattr(config, "LOG_DIR", str(tmp_path / "logs"))
