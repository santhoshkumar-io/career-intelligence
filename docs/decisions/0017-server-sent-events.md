# 0017: Streaming over Server-Sent Events

**Status:** decided, 2026-12-10 (V15; chat in V16).

**Need:** two replies take seconds, and the screen should show them as they happen. These are an upload (7–12 s for 1 resume and 5 job posts: each file's stage, each score card as soon as it's ready) and a chat answer (its words as they arrive, decision 0013).

**Considered:**
- **Server-Sent Events (SSE) over the same POST:** one-way server → browser, plain HTTP, works through nginx with buffering off. The browser reads it with `fetch` and a stream reader. (`EventSource` only does GET, so it isn't used.)
- **WebSockets:** two-way, which isn't needed. It adds its own protocol, its own proxy setup, and reconnect logic.
- **Polling `GET /state`:** simple, but late by the poll interval and wasteful. The answer text would still need a stream.

**Decided:**
- `POST /files` and (V16) `POST /chat/messages` stream events when the request has `Accept: text/event-stream`.
  - **Upload:** `progress`, `scored`, then one `done` with the report and the whole state.
  - **Chat:** `delta` pieces, then one `done` with the finished answer.
  - **Both:** an `error` event (the one error shape) only if something unexpected breaks mid-stream.
- **Without that header**, the same final result comes back as one JSON reply. Swagger's "Try it out" uses this, as does any simple client.
- **Errors found before the work starts are normal HTTP replies, not events:** `busy`, `rate_limited`, `too_many_jobs`, `invalid`, `session_expired`. The stream only opens once the work is going to run.
- **One thread runs the whole job.** The upload or answer runs from start to end in one worker thread, which hands each event to the event loop through a queue. The usage meter and the LangSmith run are context variables. Starlette would pull each piece of a sync generator in a different thread with a copied context, and they would be lost between pieces.
- **If the browser goes away mid-stream,** the thread still finishes, so the files are kept and the answer is saved. The session's change lock is held until then.
- **A `: ping` comment** goes out every 15 s on a quiet stream. Replies carry `Cache-Control: no-cache` and `X-Accel-Buffering: no`, so proxies don't hold the stream back.
- **Event names and payloads are in the OpenAPI schema:** the endpoint descriptions, plus `ProgressEvent` and `ScoredEvent` in the components. That lets the React app generate types for them.

**What it limits:**
- **Not resumable.** If the connection drops, the client fetches `GET /state` (or `GET /chat/messages`) to see where things ended up; there is no replay of events.
- **A streamed score card is early news.** The `done` state is the one to keep: for example, a resume that turns out to need "Is this your resume?" takes its early cards away.
