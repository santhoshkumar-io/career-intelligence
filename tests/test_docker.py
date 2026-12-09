"""V13: the container files say what decision 0014 says. The build is in docs/notes/v13.md."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_compose_has_health_check_limits_volume_and_env_file():
    app = yaml.safe_load((ROOT / "docker-compose.yml").read_text("utf-8"))["services"]["app"]
    assert app["env_file"] == ".env"
    assert app["mem_limit"] == "1g"
    assert app["restart"] == "unless-stopped"
    assert "logs:/app/logs" in app["volumes"]
    assert "/_stcore/health" in " ".join(app["healthcheck"]["test"])
    assert any(p.endswith(":8501") for p in app["ports"])


def test_secrets_tests_and_personal_files_stay_out_of_the_image():
    ignored = set((ROOT / ".dockerignore").read_text("utf-8").split())
    for path in (".env", "logs/", "tests/", "docs/", ".git/", "local_test_files/", ".venv/"):
        assert path in ignored, path


def test_the_image_copies_only_the_app_and_runs_as_a_normal_user():
    lines = (ROOT / "Dockerfile").read_text("utf-8").splitlines()
    copies = [x.split()[1] for x in lines if x.startswith("COPY ") and "--from" not in x]
    assert copies == ["requirements.txt", ".streamlit", "app.py", "core", "prompts"]
    assert "USER appuser" in lines
    stages = [x for x in lines if x.startswith("FROM ")]
    assert stages == ["FROM python:3.12-slim AS builder", "FROM python:3.12-slim"]
