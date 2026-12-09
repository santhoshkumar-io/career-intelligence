# 0006: Build V7 (vector search) before V6 (hand-in)

**Status:** decided, 2026-12-08. **Updated 2026-12-09:** the order is now V5 → V7 → V8–V13 → V6 (see `docs/product-plan.md`). The vectors are now embedded at upload and kept per browser tab, swept after an hour idle (decisions 0008, 0010).

**Decided:**
1. **The order is now V5 → V7 → V6.** The V6 work done so far (the README draft, `samples/`, `tests/make_samples.py` and the V6 note) was reverted, and V6 will be done again after V7, so the hand-in describes the finished app, vector search included.
2. **Chroma, kept in memory.** The resume pieces and their vectors live only for the session (Chroma's in-memory client) and are never written to disk. This keeps "no saving between visits" and the privacy rule: no resume text on disk.
3. **The V7 exit line is reworded.** The search needs the question's words, but `core/facts.py` never received them: `core/chat.py` passed only the question type and job number. So one call in `core/chat.py` now also passes the question:
   ```
   - facts = find_facts(sort.question_type, number, uploads, today)
   + facts = find_facts(sort.question_type, number, uploads, today, question)
   ```
   The exit line now reads: "In the question flow, no file other than `core/facts.py`, the new search code, and the one call in `core/chat.py` that passes the question changed."

**Why:**
- **The order:** the owner wants the hand-in to show the vector search as built, not as a "next step". V6 is still the shipped point, so it now comes last.
- **In memory:** a disk store would keep a person's resume after they leave, which the plan rules out. At 1 resume per session, rebuilding the vectors is cheap: about 500 tokens with the small embedding model.
- **The exit line:** without the question's words there is nothing to search with. The line's purpose, proving that the search sits in one place, still holds with a one-argument change. Other ways were worse: a shared global still changes `core/chat.py` and hides state, and a search without the words returns random pieces.

**What this limits:**
- **The hand-in comes later.** If time runs out during V7, V6 must still be done: the app works without V7 (decision 0001).
- **The vectors are rebuilt each session,** because they are never stored.
- **The image is bigger:** `chromadb` adds a few hundred MB to the Docker image.

**Considered:**
- **Chroma on disk,** as the plan first said: it breaks "no saving between visits".
- **Plain Python with cosine similarity:** enough for about 20 pieces, but there's no vector database to show.
- **Keeping `core/chat.py` untouched:** then the search can't work.

**When to revisit:** if the app ever saves between visits (then a disk store makes sense), or if V7 can't meet its exit check (then drop it, and V6 describes the app without it).
