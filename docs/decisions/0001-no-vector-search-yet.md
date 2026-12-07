# 0001 — No vector search (for now)

**Decided:** No vector search in V1–V6. All facts are picked from saved forms in `core/facts.py`.

**Why:** 1 resume and up to 5 job posts come to about 10,000 tokens. That fits in one GPT message. A search could miss a skill, and it adds setup with no gain at this size.

**Considered and rejected for now:**
- Chroma (local, can filter by label, for example "Job #2"): the best fit if search is added later.
- FAISS: fast, but filtering by label is awkward.
- Hosted vector databases (Pinecone, Qdrant cloud): far too much for this size.
- Embedding model: OpenAI's small model would be the pick (cheap, short clear text). The large model gains little here.

**What it limits:** answers to open questions rely on the forms, not on searching every line of the resume.

**When to revisit:** more than about 10 job posts, long resumes, or time left after V6 (that's V7).
