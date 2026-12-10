# 0008: Per-tab sessions and 1-hour expiry

**Status:** decided, 2026-12-09 (V9).

**Decided:**
- **Each browser tab gets a random session id** (`uuid4().hex`) on its first run. The tab's uploads, forms, matches, chat and search pieces all hang off it. `Uploads.session_id` carries the id into the code that needs it.
- **Expiry.** The session stores the time of the last action. On each rerun, if more than **1 hour** has passed, the tab's data is cleared, its search collections included, and the screen says: "Your session was cleared after 1 hour without activity. Please upload your files again." The tab then gets a fresh id. The rule lives in `core/session.py`, with no Streamlit and the clock passed in.
- **Search store:** collections are named `"{session_id}-{resume_id}"`. Every search call sweeps away the collections of sessions idle for more than an hour, and keeps at most 200 as a safety net (least recently used goes first). This replaces "keep the last 20 resumes" (decision 0001). The app reports each tab's activity to the store (`search.touch`) on every rerun, so an active tab's pieces are never swept.
- **`.streamlit/config.toml`:** `server.disconnectedSessionTTL = 60`, so a closed tab's memory is freed after a minute. `server.maxUploadSize = 5` stays.

**Why:**
- **No login** (the "Not building" list): a random id per tab is the simplest way to keep two people, or two tabs, apart.
- **Before V9 the search store was shared by the whole process.** Two tabs with the same resume would share one collection, and one tab's "keep 20" rule could drop another's pieces. Now nothing is shared.
- **Expiry** keeps memory bounded and a resume from sitting in memory after its owner leaves.

**What it limits:**
- **A refresh starts over.** Streamlit gives a refreshed tab a new session, and nothing is saved between visits. Files must be uploaded again.
- **An open but idle tab loses its data after an hour.**
- **The sweep runs only on a search call.** A store with no searches keeps idle collections until the next search, or until the app restarts.
- **All in one process's memory.** Several app copies behind a load balancer would each have their own store. Production needs a shared store (see the README).

**Update, 2026-12-10 (V14, V17):** the rules stay the same (one random id per tab, 1 hour idle, the same message), but they now live in the API and the React screen.
- **The API** keeps sessions in memory (`api/store.py`). An unknown or expired id gets 410 with the same expiry message (decision 0015). Ids are now `secrets.token_hex(16)`.
- **The browser keeps the id in `sessionStorage`** (key `cia.session`) and sends it in the `X-Session-ID` header.
  - **A refresh now keeps the data.** The tab keeps its id, so the files, scores and chat come back from the API. This replaces "A refresh starts over" below.
  - Closing the tab drops the id. Each tab has its own, as before.
  - The id is never put in a URL or a cookie, so it isn't sent anywhere by itself and isn't kept in history.
- **On a 410** the screen starts a new session, clears its cache and shows the expiry message until dismissed.
- **"Start over"** (new in v2) asks first, then deletes the session on the server (`DELETE /sessions/current`) and starts a new one. The hourly limits stay, because they count per address, not per session.
- `.streamlit/config.toml` goes away with Streamlit in V20.

**Considered:**
- **Login and saved sessions:** on the "Not building" list.
- **A timer thread that sweeps the store:** more moving parts. Sweeping on use is enough at this size.
- **Keying the store by resume id only, as before:** tabs would share vectors.
