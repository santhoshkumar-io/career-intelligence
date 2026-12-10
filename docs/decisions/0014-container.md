# 0014: The container

**Status:** replaced by 0018 (V20: two containers, no Streamlit). Decided 2026-12-09 (V13).

**Decided:**
- **`docker compose up --build`** is the one command. One service, `app`, on port 8501 (`PORT=8600 docker compose up` if 8501 is taken on the host).
- **Two-stage image** on `python:3.12-slim`: the builder installs `requirements.txt` into a virtualenv; the runtime image gets only that virtualenv plus `app.py`, `core/`, `prompts/` and `.streamlit/`. It runs as `appuser` (uid 10001), not root.
- **Keys come from `.env` at run time** (`env_file`), never copied into the image; `.dockerignore` also leaves out `logs/`, tests, docs, samples, `local_test_files/`, `.git` and caches.
- **Logs** go to a named volume, `logs:/app/logs`, so `app.jsonl` outlives restarts and rebuilds, and to the console, so `docker compose logs` shows the same lines.
- **Limits:** `mem_limit: 1g`, `restart: unless-stopped`, and a health check on `/_stcore/health` every 30 s (30 s start period).

**Measured** (2026-12-09, Docker 29.9.3): image 1.04 GB, most of it Chroma's dependencies; healthy about 9 s after start; 212 MiB memory used after an upload.

**What it limits:**
- **One container, one process.** Sessions, rate limits and the vector store live in memory (0006, 0008, 0009), so a second replica would split them. Scaling out needs Redis for sessions and limits and a managed vector store first (README, production).
- **No HTTPS.** Put it behind a reverse proxy or a platform load balancer for anything public.
- **The image is large** because of Chroma. A slimmer one would need a different vector store.
