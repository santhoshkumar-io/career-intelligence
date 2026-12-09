# 0007: Models, one shared client, time limits and retries

**Status:** decided, 2026-12-09. **Supersedes 0004** (the main model is unchanged; the rest is new).

**Decided:**

| Job | Model | Env var |
|---|---|---|
| Main: resume form, job form, matching, chat answer | `gpt-5.4-mini-2026-03-17` (pinned snapshot) | `OPENAI_MODEL` |
| Sorter (router): question type and job | `gpt-6-luna`, reasoning effort `none` | `OPENAI_ROUTER_MODEL` |
| Search (embeddings) | `text-embedding-3-small` | `OPENAI_EMBED_MODEL` |

- All three are set in one place, `core/config.py`. Each can be overridden from the environment.
- **One place builds clients:** `core/llm.py`. One sync client for the app, and one async client per event loop (V10). There's no longer a new client on every call.
- **Every call has a 30-second time limit.**
- **Retries use the SDK's built-in retry,** which backs off and retries only connection errors, timeouts, 408, 409, 429 and 5xx:
  - 2 retries for upload calls (forms, match, embeddings)
  - 1 for chat calls (sorter, answer), because a person is waiting
  - A refused key (401) is never retried
- The existing "badly shaped reply → try once more" loop (`TRIES = 2`) stays on top.
- **Real environment variables now win over `.env`** (`load_dotenv(override=False)`). That is the usual rule, and it lets Docker and a host set the values.

**Why these models:**
- **The plan first named `gpt-4.1-mini` (main) and `gpt-4o-mini` (sorter), to cut cost.** Both are on OpenAI's deprecations page with a **shutdown on Jan 14, 2027**, five weeks after this decision. OpenAI names `gpt-6-luna` as the replacement for both. Building a release on models that are about to be shut down was rejected.
- **The main model stays `gpt-5.4-mini`.** It is active, pinned, and already passes the 23 live questions (V5, V7). Forms, matching and answers decide every score, so quality matters more than the per-call price here.
- **The sorter moves to `gpt-6-luna`.** Sorting is a small job with a fixed form: 5 types plus a job. Luna is OpenAI's newest small model and costs 7.5× less per input token and 9× less per output token than the main model. It reasons by default, so the effort is set to `none` to keep it fast.
- **Considered:**
  - `gpt-6-luna` for everything: the cheapest, but an untested drop in matching and answer quality.
  - `gpt-6.1-terra` as the main model: a little dearer than `gpt-5.4-mini`, with nothing to gain on this task.

**Prices** (standard tier, USD per 1M tokens, from developers.openai.com/api/docs/pricing and each model's page, **checked 2026-12-09**):

| Model | Input | Cached input | Output |
|---|---|---|---|
| `gpt-5.4-mini` | 0.75 | 0.075 | 4.50 |
| `gpt-6-luna` | 0.10 | 0.01 | 0.50 |
| `text-embedding-3-small` | 0.02 | n/a | n/a |

Each call is now priced by its own model, so a question's cost adds the sorter at luna's price and the answer at the main model's price.

**Prompt caching:** every prompt sends its fixed instructions first (`instructions`) and the changing parts last (history, question, facts, document). The sorter's input is kept small: the last 6 messages, each cut to 300 characters, then the question.

**Test results:** see `docs/notes/v8.md`.

**What it limits:**
- **`gpt-6-luna` can't be pinned.** OpenAI publishes only the alias, so the sorter can change when OpenAI updates it. The live question set is the check; `OPENAI_ROUTER_MODEL` can move it back.
- **A stale key set in the system now wins over `.env`.** It must be removed from the system (see the setup note in 0004).
- **Prices are copied by hand** into `config.PRICES`.

**When to revisit:**
- when OpenAI deprecates `gpt-5.4-mini`;
- if the sorter starts sorting test questions wrongly;
- if cost matters more than the small quality risk of moving the main model to luna (run the live set first).
