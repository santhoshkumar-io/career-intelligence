# 0010: Parallel calls and one Analyse button

**Status:** decided, 2026-12-09 (V10).

**Decided:**
- **One upload form** holds the resume box and the job posts box, with a single **Analyse** button, so a full set is processed in one go. "Replace your current resume?" and "Is this your resume / a job post?" show after processing, as before.
- **`core/pipeline.py`** runs the upload with `asyncio` and the async OpenAI client. Streamlit calls it through `Uploads.offer(...)`, which uses `asyncio.run(...)`.
  1. **Code checks first**, for every file, with no model: job count, copies, type, size, real type, length, word check.
  2. **Then, at the same time,** at most **7 calls at once** (`asyncio.Semaphore(7)`): the resume form, the resume's search pieces (embedded now, at upload), and each job form.
  3. **Each job's match starts as soon as its own form is back.** It doesn't wait for the other forms, nor for the resume form: matching reads the resume *text*. A new resume is matched against the job posts already kept straight away.
- **One file failing never blocks the others.** A file whose form failed is kept aside with **Retry** and **Remove**, and holds its job slot. A failed match keeps its **Retry** on the score card, as before.
- **The same file again this session** (after removal, or on Retry) reuses its saved form: no new call.
- **Unsure job posts** are matched only after the user says Yes.
- **A resume that isn't kept loses its matches and search pieces.** That covers the wrong box, neither, "No, remove it", "No, keep current", and a replaced or removed resume.
- **Scores** are still worked out by `core/score.py` from the saved matches, so the same matches give the same score as before V10.

**Why 7:** a full set is 1 resume form + 1 embedding + 5 job forms = 7, so they all start together. Each match then takes a free slot as its form finishes. A higher cap gains nothing at this size and makes rate-limit errors from OpenAI more likely.

**Why matches start per job:** the slowest job form decides when *its* match can start, not everyone's. Waiting for all forms would add the slowest form's time to every match.

**Measured** (`python -m tests.check_upload_time`, 1 resume + 5 job posts, real OpenAI calls, 2026-12-09):
- In parallel: **6.8 s, 7.2 s and 11.7 s** over 3 runs (target: under 30 s).
- One call at a time (`CONCURRENCY = 1`): **30.8 s**.
- 11 GPT calls and about $0.014 per full upload. Embedding cost isn't counted yet; that comes in V12.

**Two technical points:**
- **An async OpenAI client belongs to the event loop that made it,** and each `asyncio.run` makes a new loop. So `core/llm.py` builds one async client per loop and closes it when the run ends. It is still the only file that builds clients (0007).
- **Loading Chroma takes about 2 s.** The first store inside an upload stalled the whole upload. Chroma is now loaded in the background when the app starts (`search.warm_up()`), and storing runs in a worker thread.

**What it limits:**
- **A resume that turns out not to be kept was matched for nothing.** Matching starts from the text, before the resume form says what the file is. That's a few cheap calls, only in that case.
- **The screen waits for the whole set.** Scores appear together when the slowest chain ends, not one by one.
- **The UI changed:** files are sent only when Analyse is pressed.

**Considered:**
- **Threads instead of asyncio:** fine for 11 calls, but the SDK's async client gives clean time limits and cancellation.
- **Waiting for every form, then matching all:** simpler, but it adds the slowest form's time to every match.
- **Showing each score as it arrives:** Streamlit reruns the whole page, so this needs a fragment or a background thread. Not needed to meet 30 s.

**Update (V15, 2026-12-10):** "showing each score as it arrives" is now done. `Uploads.offer` and `pipeline.run` take an optional `on_event` callback (default `None` changes nothing), fired for each file at `checked`, `form_done`, `matched`, then `kept`, `ask`, `removed` or `failed`. The API streams these to the browser (decision 0017), and sends each job's score card as soon as its match and the resume's form are both known. The card is worked out by `core.score.score`, the same function `fit()` uses. No card is streamed early for a new resume that would replace the current one.
