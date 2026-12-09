# 0001 — No vector search (for now), then search for open questions (V7)

**Status:** decided for V1–V5; **changed in V7** (2026-12-08). See "What changed in V7" below.

## The first decision (V1–V5)

**Decided:** No vector search in V1–V6. All facts are picked from saved forms in `core/facts.py`.

**Why:** 1 resume and up to 5 job posts come to about 10,000 tokens. That fits in one GPT message. A search could miss a skill, and it adds setup with no gain at this size.

**Considered and rejected for now:**
- Chroma (local, can filter by label, for example "Job #2"): the best fit if search is added later.
- FAISS: fast, but filtering by label is awkward.
- Hosted vector databases (Pinecone, Qdrant cloud): far too much for this size.
- Embedding model: OpenAI's small model would be the pick (cheap, short clear text). The large model gains little here.

**What it limits:** answers to open questions rely on the forms, not on searching every line of the resume.

**When to revisit:** more than about 10 job posts, long resumes, or time left after V6 (that's V7).

## What changed in V7

**Changed:** experience and interview-prep questions now search the resume. Instead of the whole resume text, GPT gets the resume form plus the **3 resume pieces closest to the question**.
- **Pieces:** `core/pieces.py` cuts the resume by meaning, with no GPT: one piece per section, one per job (a new job starts at a line with a date range), and one per project. Each gets a label, such as "Job: Software Engineer, Lakeside Payments". A piece over 1,200 characters is cut into parts.
- **Vectors:** OpenAI's `text-embedding-3-small`, as picked above.
- **Store:** Chroma, in memory only (decision 0006). It holds the vectors and labels, not the resume text, and nothing is written to disk.
- **When:** the pieces are embedded the first time a resume gets an open question, then kept by the resume's id, for the last 20 resumes.
  - *Changed in V10 (decision 0010):* the pieces are embedded at upload, beside the forms, not at the first open question. A resume that isn't kept has its pieces dropped.
  - *Changed in V9 (decision 0008):* collections are kept per browser tab, named `"{session_id}-{resume_id}"`. Instead of "the last 20 resumes", each search call sweeps away collections whose tab has been idle for more than an hour, with a hard cap of 200.
- **Interview prep** searches with the question plus the job's title and must-have skills.
- **Where:** only `core/facts.py` uses the search (`core/search.py`). `core/chat.py` changed by one line, to pass the question.

**What did not change:**
- **Proof lines** are still checked against the whole resume text (V5).
- **Other question types:** skill gaps and compare use the saved match results and score cards, as before. Off-topic questions never reach the facts.
- **No numbers come from the search.** Scores and years are still worked out by code.

**Why change it now:**
- The owner wanted the hand-in to show vector search built, not as a "next step" (decision 0006).
- **Less noise for GPT:** it gets the pieces that matter instead of the whole resume, and each piece is labelled with its job or project. That matters more as resumes get longer.
- **Safe to add:** if the search can't run (no key, OpenAI unreachable, a Chroma error), the app sends the whole resume text, exactly as before V7. A short resume of 3 pieces or fewer isn't searched at all.

**What it limits:**
- **A search can miss.** On the test resume, 4 of the 5 open questions had the right piece in the top 3. The miss ("Have I built anything on my own, outside my jobs?") was still answered correctly, because the resume form lists the projects. The form is always sent, so a missed piece costs detail, not the answer.
- **More OpenAI calls:** one per resume to embed its pieces, and one per open question. At $0.02 per 1M tokens that is about $0.00001 per resume and $0.000001 per question. They aren't counted in the question log's tokens or cost (`core/usage.py` counts GPT calls only).
- **Bigger image:** the Docker image grew from 616 MB to 989 MB.
- **Embedded again after a restart,** because nothing is stored on disk.

**Considered:**
- **Searching for every question type:** skill gaps and compare already have exact, code-built facts, so a search would only add a way to miss.
- **Sending all the pieces, ranked:** that's the whole resume again, with no gain.
- **More pieces (top 5):** most of the 7 pieces of a short resume, so close to sending it whole. 3 keeps GPT's input small, and the form covers the rest.
- **Plain Python with cosine similarity:** enough for 20 pieces, but no vector database to show (decision 0006).

**When to revisit:** if answers to open questions get worse than before V7 (switch back by not passing the question, which sends the whole text), or if resumes get long enough that the top 3 is too few.
