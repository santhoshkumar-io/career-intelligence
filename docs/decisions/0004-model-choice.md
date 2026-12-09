# 0004 — Which GPT model

**Status:** decided, 2026-12-08. **Superseded by 0007** (2026-12-09): the main model is the same, the sorter now uses `gpt-6-luna`, and the setup note below changed.

**Decided:** OpenAI `gpt-5.4-mini`, pinned to the snapshot `gpt-5.4-mini-2026-03-17`. It's set in one place, `core/config.py`, and `OPENAI_MODEL` in `.env` can override it.

**Why:**
- It's the newest small "mini" model the account can use. It's cheap and fast, and filling a fixed form doesn't need a bigger model.
- It works with structured output (`client.responses.parse`), so every reply comes back in the Pydantic shape (rule 3).
- Pinning the snapshot means the same model answers every time, even when OpenAI moves the `gpt-5.4-mini` name to a newer version.

**Questions answered:**
1. Which model? `gpt-5.4-mini`, confirmed on 2026-12-08 by listing the models the key can use.
2. Is there a working API key, and who pays? Yes, the project owner's own key, in `.env` (never committed).
3. Does the task say which model or provider to use? No. OpenAI is fine.

**Setup note:** this machine also had an old, expired `OPENAI_API_KEY` set in Windows. `core/config.py` loads `.env` with `override=True`, so the key in `.env` always wins.

**Setup note, updated in V8 (decision 0007):** `core/config.py` now loads `.env` with `override=False`, so a real environment variable wins. A stale key set in Windows must now be **removed from the system** (System Properties → Environment Variables → delete the user variable `OPENAI_API_KEY`), not hidden by `.env`.

**Considered:**
- **A bigger top model:** only if the test questions fail with the small one.
- **A free model on the laptop, such as Llama:** slower, and weaker at fixed forms.
- **Claude or Gemini:** fine, but the course and the key are OpenAI.
- **`gpt-4o-mini` / `gpt-4.1-mini`:** older and weaker, and cheaper only by a little at this app's volume.

**When to revisit:** if more than 3 of the test questions fail because of answer quality, or if forms keep failing the Pydantic check.
