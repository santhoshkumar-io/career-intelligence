# 0018: Two containers, the API and the web app

**Status:** decided, 2026-12-10 (V20). Replaces 0014, which ran the Streamlit app in one container.

**Decided:**
- **`docker compose up --build`** is still the one command. Then http://localhost:8080 (the app) and http://localhost:8080/api/docs (Swagger). `PORT=8600 docker compose up` if 8080 is taken.
- **`api`** is the FastAPI app (decision 0015) in the same two-stage, non-root image as before:
  - it copies only `api/`, `core/` and `prompts/`;
  - it runs `uvicorn api.main:app --workers 1 --proxy-headers`;
  - its health check is `/api/v1/health`.

  It isn't published on the host; only `web` can reach it. It gets `.env` (`env_file`), the `logs` volume, `mem_limit: 1g` and `restart: unless-stopped`.
- **`web`** builds the React app with Node 26.13.1, then serves `dist/` with unprivileged nginx 1.31.7. The image has no Python and no key, and it starts only once `api` is healthy. nginx:
  - sends any unknown path to `index.html` (single-page fallback), and keeps hashed `/assets/` files for a year;
  - passes `/api/` to `api:8000` with buffering off both ways and 300 s read and send timeouts, so upload progress and answers stream as they happen;
  - allows bodies up to `client_max_body_size 32m` (the API checks again);
  - never gzips event streams;
  - writes an access log with no headers, no referrer and no query string, so the session id is never logged.
- **The real address for the hourly limits.** nginx sets `X-Forwarded-For` to the browser's address, overwriting rather than appending, so a browser can't claim another address. The API trusts that header only from the web container: compose gives the network a fixed subnet (172.30.83.0/24), gives `web` the fixed address 172.30.83.10, and sets `FORWARDED_ALLOW_IPS` to that address.
- **Security headers** on every page: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`, and a Permissions-Policy turning off camera, microphone and location. The Content-Security-Policy differs by page:
  - **The app:** `default-src 'self'`, with `script-src 'self'` and `connect-src 'self'` (no inline or outside scripts, and no calls to any other site), `object-src 'none'`, `frame-ancestors 'none'` and `base-uri 'self'`. `style-src` also allows `'unsafe-inline'`. Radix's dialogs inject a small `<style>` that locks page scrolling, and its content changes with the scrollbar width, so a hash can't cover it. Without it the browser logged a CSP error and the page behind a dialog scrolled. Inline styles can't run code.
  - **`/api/docs` and `/api/redoc`:** FastAPI's pages load Swagger UI and ReDoc from cdn.jsdelivr.net (and ReDoc's fonts from Google) and start with an inline script, so these two pages alone allow those.
  - **API replies:** `default-src 'none'`.
- **Streamlit is gone:** `app.py`, `.streamlit/`, its test and its requirement. `main` and the `v1` tag keep it.

**Measured** (2026-12-10, Docker 29.9.3):
- **Images:** api 662 MB (most of it Chroma), web 61 MB.
- **Startup:** the API is healthy 6 s after a restart.
- **Memory:** after a full session, the API uses 160 MiB and web 15 MiB.
- **Timings:** full timings are in `docs/notes/v20.md`.

**What it limits:**
- **Still one API process.** Sessions, limits and the vector store are in memory (0006, 0008, 0009, 0015). A second API copy needs Redis and a managed vector store first (README, production).
- **The fixed subnet could clash** with a network already on the host. Then change the subnet and both addresses in `docker-compose.yml` together; a test checks that they agree.
- **No HTTPS.** For anything public, put it behind a load balancer or a proxy that ends TLS, and add HSTS there.
- **The docs pages depend on a CDN.** Without internet access, Swagger and ReDoc don't load; the API and the app still work.
