# 0012: Monitoring: one log line per call, optional LangSmith

**Status:** decided, 2026-12-09 (V12). Updates 0005.

**Decided:**
- **One log file, two kinds of line,** in `logs/app.jsonl` and on the console:
  - `call`: one per model call (`fill_resume`, `fill_job`, `match`, `embed`, `sort`, `answer`): request id, session id (first 12 characters), step, model, input/cached/output tokens, cost, seconds, tries (bad-shape retries included) and an error *type name*.
  - `action`: one per user action (`upload`, `match`, `question`): the same ids, model calls, tokens, cost and seconds, plus fixed fields for the action (question type, job id, proof lines dropped, search fallback; files, kept, failed) and `rate_limited` for a refused one.
- **Rotation:** `RotatingFileHandler`, 5 files of 5 MB at most.
- **Embeddings are priced** (`text-embedding-3-small`, $0.02 per 1M tokens), so the cost per session from the log is complete.
- **A request id** is made per action and carried by every call inside it, through asyncio tasks (the upload) and worker threads (the V11 question prefetch, started with a copied context).
- **LangSmith is optional.** It's on only when `LANGSMITH_API_KEY` is set and `LANGSMITH_TRACING=true`. Each action is a parent run and each model call a child run, with the ids, step and model as metadata, the token counts and cost added at the end, and the tags `rate_limited`, `proof_lines_dropped=N` and `search_fallback`.
- **Nothing personal leaves the machine.** Runs are made with empty inputs and outputs, and the LangSmith client hides inputs and outputs as well (`hide_inputs`, `hide_outputs`) and leaves out the machine's runtime details (`omit_traced_runtime_info`). A tracing failure is swallowed: the app goes on.

**Why our own runs, not `wrap_openai`:** in langsmith 0.16.10 it traces `responses.create` and `responses.parse` only: not `responses.stream` (the V11 answer) and not embeddings. It also wraps a client object, and `with_options(...)` (how `core/llm.py` sets retries and time limits) makes a new, unwrapped one. Wrapping each call in `usage.track(step, model)` covers every call in one place and puts the same fields in the log and the trace.

**Proof** (`tests/test_monitoring.py`, real SDK over a fake network):
- After an upload of 1 resume + 3 job posts and 5 questions: one `call` line per request that reached the network, one `action` line per action, and each action's counts equal the sum of its calls.
- Searching the log for every resume line longer than 12 characters, the email, the phone, the name, the questions and the file name finds nothing.
- With LangSmith on and a fake LangSmith server: 52 runs sent, with the step names and ids, and none of that text in them.

**What it limits:**
- **Answer quality still can't be read from the log or the traces,** by design (0005). Debugging a bad answer means reproducing it.
- **The log lives in one container.** Shipping it to a log service is a production step (README).
- **LangSmith metadata holds the session id prefix.** It's random, not personal, but it does let runs from one tab be grouped.

**Considered:** `wrap_openai` (above); OpenTelemetry (more setup than this needs); logging the question with personal data masked (masking misses things; ruled out in 0005).
