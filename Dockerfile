# The API image (decision 0018, which replaces 0014). Two stages: the builder installs the
# packages into a virtualenv; the runtime image gets only that virtualenv and the app's own
# code (api/, core/, prompts/), and runs as a normal user. The screen is a separate image (web/).

FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY requirements.txt .
RUN pip install -r requirements.txt

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    ANONYMIZED_TELEMETRY=False \
    FORWARDED_ALLOW_IPS=127.0.0.1
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv

# Only what the API needs: no tests, docs, samples, web, logs or .env (see .dockerignore too).
COPY api ./api
COPY core ./core
COPY prompts ./prompts

RUN useradd --create-home --uid 10001 appuser && mkdir -p /app/logs && chown appuser /app/logs
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health', timeout=4)"
# One worker: sessions and limits live in memory (decision 0015). Proxy headers are trusted only
# from FORWARDED_ALLOW_IPS, which docker-compose.yml sets to the web container's address.
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
