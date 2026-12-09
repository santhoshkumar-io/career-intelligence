# 0005: Question log and cost

**Status:** decided, 2026-12-08. **Updated by 0012 (V12):** the log is now `logs/app.jsonl`, rotated, with one line per model call plus one per action; embeddings are priced too. The privacy rules below are unchanged.

**Decided:**
- **Where the log goes:** one JSON line per chat question, written to `logs/questions.jsonl` and to the console. `logs/` is git-ignored and left out of the Docker build. In Docker, `docker logs` shows the same lines. `LOG_DIR` in `.env` can move the file.
- **What a line holds:** only fixed fields:
  - time
  - question type
  - job number
  - GPT calls
  - input and output tokens
  - cost in USD
  - seconds
  - proof lines dropped
  - error (the app's own fixed message)
- **What a line never holds:** the question, the answer, file names, resume text, phone numbers or emails (rule 6). `log_question` takes keyword arguments only, so free text can't slip in under another field name.
- **Cost:** worked out from the tokens OpenAI reports for each call, at OpenAI's list price for the pinned model. On 2026-12-08 that was $0.75 per 1M input tokens, $0.075 per 1M cached input tokens and $4.50 per 1M output tokens, from OpenAI's `gpt-5.4-mini` model page. The prices are set in one place, `core/config.py` `PRICES`. For a model that isn't listed, the cost is logged as empty rather than guessed.

**Why:**
- **Why a JSON file:** a file can be searched afterwards. That's how the V5 exit check proves that no personal data reaches the log. JSON lines can also be read by any log tool later.
- **Why the console too:** in Docker, the console is where logs are normally collected.
- **Why only fixed fields:** this is the simplest way to keep personal data out. There's nothing to redact if free text is never written.

**What this limits later:**
- **Answer quality isn't in the log.** Debugging a bad answer means reproducing it, because the question and answer aren't kept. That's a deliberate privacy trade-off.
- **No rotation:** the file grows without limit. That's fine for a single-user demo, but a real deployment would rotate it or send the lines to a log service. ELK is on the "Not building" list.
- **Prices change.** If OpenAI changes the price or the model changes (decision 0004), `PRICES` has to be updated by hand.

**Considered:**
- **Console only:** nothing to search afterwards, so the exit check would need captured output.
- **Logging the question with personal data masked out:** masking can miss things (names, addresses), and the plan rules out resume text in the log.
- **An observability service such as Langfuse or OpenTelemetry:** too much setup for this task. It's mentioned as a next step instead.

**When to revisit:** if the app is deployed for real users (add rotation and a log service), or when the model or its price changes.
