"""V20: the container files say what decision 0018 says. The build is in docs/notes/v20.md."""

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"


def compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text("utf-8"))


def test_the_api_is_not_published_and_gets_the_keys_logs_limits_and_a_health_check():
    api = compose()["services"]["api"]
    assert "ports" not in api  # only web can reach it
    assert api["env_file"] == ".env"
    assert api["mem_limit"] == "1g"
    assert api["restart"] == "unless-stopped"
    assert "logs:/app/logs" in api["volumes"]
    assert "/api/v1/health" in " ".join(api["healthcheck"]["test"])


def test_web_is_published_waits_for_a_healthy_api_and_gets_no_keys():
    services = compose()["services"]
    web = services["web"]
    assert web["ports"] == ["${PORT:-8080}:8080"]
    assert web["depends_on"]["api"]["condition"] == "service_healthy"
    assert "env_file" not in web and "environment" not in web
    assert "healthcheck" in web


def test_the_api_trusts_forwarded_addresses_from_the_web_container_only():
    services = compose()["services"]
    web_ip = services["web"]["networks"]["inside"]["ipv4_address"]
    assert services["api"]["environment"]["FORWARDED_ALLOW_IPS"] == web_ip
    assert "--proxy-headers" in (ROOT / "Dockerfile").read_text("utf-8")


def test_secrets_tests_docs_and_the_web_app_stay_out_of_the_api_image():
    ignored = set((ROOT / ".dockerignore").read_text("utf-8").split())
    for path in (
        ".env",
        "logs/",
        "tests/",
        "docs/",
        "web/",
        ".git/",
        "local_test_files/",
        ".venv/",
    ):
        assert path in ignored, path


def test_the_api_image_copies_only_the_api_and_runs_as_a_normal_user_with_one_worker():
    text = (ROOT / "Dockerfile").read_text("utf-8")
    lines = text.splitlines()
    copies = [x.split()[1] for x in lines if x.startswith("COPY ") and "--from" not in x]
    assert copies == ["requirements.txt", "api", "core", "prompts"]
    assert "USER appuser" in lines
    assert [x for x in lines if x.startswith("FROM ")] == [
        "FROM python:3.12-slim AS builder",
        "FROM python:3.12-slim",
    ]
    assert '"--workers", "1"' in text


def test_the_web_image_is_node_then_unprivileged_nginx_with_pinned_versions():
    lines = (WEB / "Dockerfile").read_text("utf-8").splitlines()
    stages = [x.split()[1] for x in lines if x.startswith("FROM ")]
    assert len(stages) == 2
    assert stages[0].startswith("node:") and stages[1].startswith("nginxinc/nginx-unprivileged:")
    for image in stages:
        assert re.search(r":\d+\.\d+\.\d+-", image), image  # an exact version, never "latest"
    ignored = set((WEB / ".dockerignore").read_text("utf-8").split())
    for path in ("node_modules/", ".env", "e2e/", "src/test/"):
        assert path in ignored, path


def test_nginx_streams_the_api_and_sends_the_security_headers():
    conf = (WEB / "nginx.conf").read_text("utf-8")
    proxy = (WEB / "api-proxy.conf").read_text("utf-8")
    headers = (WEB / "security-headers.conf").read_text("utf-8")
    assert "client_max_body_size 32m;" in conf
    assert "try_files $uri /index.html;" in conf  # single-page fallback
    assert "proxy_pass http://api:8000;" in proxy
    assert "proxy_buffering off;" in proxy and "proxy_request_buffering off;" in proxy
    assert "proxy_set_header X-Forwarded-For $remote_addr;" in proxy  # never the browser's claim
    assert "proxy_read_timeout 300s;" in proxy
    assert "nosniff" in headers and "Referrer-Policy" in headers
    # The app's own page: same-origin scripts, styles and connections only, never framed.
    app_csp = re.search(r'location / \{.*?Content-Security-Policy "([^"]+)"', conf, re.S)[1]
    assert "script-src 'self';" in app_csp and "connect-src 'self';" in app_csp
    assert "frame-ancestors 'none'" in app_csp and "object-src 'none'" in app_csp
    # Scripts are never inline or eval'd. Inline styles are allowed: Radix's dialogs inject a
    # scroll-lock <style> whose content changes with the scrollbar width (decision 0018).
    script_src = re.search(r"script-src ([^;]+);", app_csp)[1]
    assert script_src == "'self'"
    # The access log has no headers, so never the session id.
    assert "$http_x_session_id" not in conf and "access_log /dev/stdout plain;" in conf
