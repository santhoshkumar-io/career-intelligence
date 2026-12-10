# 0015: A web API with FastAPI

**Status:** decided, 2026-12-10 (V14).

**Why an API:** reviewers of v1 asked for a real HTTP API and a React screen. Streamlit called `core/` from inside the screen, so nothing else could use the logic. An API puts one documented contract between the screen and `core/`: React (V17) and anything later (a mobile app, another service) use the same calls.

**Considered:**
- **FastAPI:** the app already uses Pydantic for every GPT reply, so the request and reply shapes are Pydantic too. Swagger UI, ReDoc and the OpenAPI schema come built in, and plain `def` routes run in a thread pool, which `core/` needs (below).
- **Flask:** smaller, but the OpenAPI docs and request checks would have to be added by hand.
- **Django REST Framework:** brings a database layer and admin the app doesn't use.

**Decided:**
- **Layers:** `web/` → HTTP → `api/` → `core/`. `api/` checks input, calls `core/` and shapes output; no business logic. `core/` imports no web framework (a test checks this).
- **Versioned paths:** everything under `/api/v1`. Docs at `/api/docs` (Swagger) and `/api/redoc`, schema at `/api/openapi.json`, committed as `docs/openapi.json` (a test fails if it's stale; `python -m api.export_openapi` rewrites it).
- **One error shape** for every non-2xx reply: `{"error": {code, message, retry_after_seconds, request_id}}`.
  - Codes: `bad_request` 400, `not_found` 404, `busy` 409, `session_expired` 410, `too_large` 413, `invalid` 422, `rate_limited` 429, `internal` 500.
  - Messages come from `core/` unchanged where `core/` has one.
  - A 500 never carries exception text; the log gets the class name only, because an exception's text can hold file content.
- **Request id:** every reply has `X-Request-ID`. `usage.action(..., request_id=)` takes it, so the reply header and the log lines carry the same id (a small `core/` change, approved).
- **Sessions in memory** (`api/store.py`), replacing Streamlit's `session_state`:
  - `POST /api/v1/sessions` returns an id. Every other call sends it in the `X-Session-ID` header, declared as an apiKey scheme so Swagger's **Authorize** works.
  - An unknown or expired id (1 hour idle, as in 0008) gives 410 with the existing expiry message.
  - A sweeper clears expired sessions every minute, and so does the request path.
  - `DELETE /api/v1/sessions/current` is "Start over".
  - Session ids are now `secrets.token_hex(16)`, a full 128-bit random id (it was `uuid4`, 122 random bits).
- **One change per session at a time:** a second change gets 409 `busy` straight away instead of waiting. Reads don't take the lock.
- **Plain `def` routes** for anything that calls `Uploads` or `Chat`: `core/` runs `asyncio.run(...)` inside, which can't run on the server's event loop.

**What it limits:**
- **One worker process.** Sessions live in this process's memory, so `uvicorn --workers 1`, said in `api/main.py` and the compose file. More copies need a shared store (Redis) for sessions and rate limits first (README, production plan).
- **A restart clears every session**, as v1's did.
