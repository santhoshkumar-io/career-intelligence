# V13 (decision 0014): two stages. The builder installs the packages into a virtualenv; the
# runtime image gets only that virtualenv and the app's own files, and runs as a normal user.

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
    ANONYMIZED_TELEMETRY=False
WORKDIR /app
COPY --from=builder /opt/venv /opt/venv

# Only what the app needs: no tests, docs, samples, logs or .env (see .dockerignore too).
COPY .streamlit ./.streamlit
COPY app.py ./
COPY core ./core
COPY prompts ./prompts

RUN useradd --create-home --uid 10001 appuser && mkdir -p /app/logs && chown appuser /app/logs
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health', timeout=4)"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
