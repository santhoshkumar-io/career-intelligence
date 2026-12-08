"""Find the resume pieces closest to a question: vector search with Chroma (V7).

- The pieces come from core/pieces.py. Each one is turned into numbers (a vector) with
  OpenAI's small embedding model, once per resume, the first time it's searched.
- The vectors live in Chroma's in-memory client only. Nothing is written to disk, and
  everything is gone when the app stops (decision 0006).
- Chroma is given our own vectors, so it never downloads its own embedding model.
- A resume is known by its id (a hash of the file), so the same resume is never embedded twice
  while the app runs. Only the last KEEP resumes are kept.

Any failure raises SearchError. The caller then falls back to the whole resume text.
Nothing here logs resume text (rule 6).
"""

import threading
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

import openai

from core import config
from core.pieces import Piece, cut

EMBED_MODEL = "text-embedding-3-small"  # decision 0001
TOP = 3  # pieces returned per question
KEEP = 20  # resumes kept in memory at once; the oldest is dropped

Embedder = Callable[[list[str]], list[list[float]]]


class SearchError(Exception):
    """The search couldn't run. Never shown to the user: the app uses the whole text instead."""


def embed(texts: list[str]) -> list[list[float]]:
    """One OpenAI call for all the texts."""
    if not config.api_key():
        raise SearchError("no API key")
    client = openai.OpenAI(api_key=config.api_key())
    try:
        reply = client.embeddings.create(model=EMBED_MODEL, input=texts)
    except openai.OpenAIError as e:
        raise SearchError(type(e).__name__) from e
    return [item.embedding for item in reply.data]


def top_pieces(
    resume_id: str, text: str, query: str, k: int = TOP, embedder: Embedder | None = None
) -> list[Piece]:
    """The k pieces of this resume closest to the query, closest first."""
    embedder = embedder or embed
    pieces = cut(text)
    if len(pieces) <= k:
        return pieces  # nothing to choose between: no search, no calls
    try:
        collection = _collection(resume_id, pieces, embedder)
        found = collection.query(query_embeddings=embedder([query]), n_results=k)
        return [pieces[int(i)] for i in found["ids"][0]]
    except SearchError:
        raise
    except Exception as e:  # Chroma or a bad vector: fall back, never crash the chat
        raise SearchError(type(e).__name__) from e


def piece_text(piece: Piece) -> str:
    """What gets embedded: the label helps, e.g. "Project: Expense tracker"."""
    return f"{piece.label}\n{piece.text}"


# ---------- The in-memory store ----------

_lock = threading.Lock()
_store: Any = None
_kept: OrderedDict[str, None] = OrderedDict()  # collection names, oldest first


def _client() -> Any:
    global _store
    if _store is None:
        import chromadb  # imported here: slow to load, and only needed for open questions
        from chromadb.config import Settings

        _store = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    return _store


def _collection(resume_id: str, pieces: list[Piece], embedder: Embedder) -> Any:
    name = f"resume-{resume_id}"
    with _lock:
        if name in _kept:
            _kept.move_to_end(name)
            return _client().get_collection(name)
    vectors = embedder([piece_text(p) for p in pieces])  # outside the lock: a network call
    with _lock:
        store = _client()
        collection = store.get_or_create_collection(
            name, embedding_function=None, configuration={"hnsw": {"space": "cosine"}}
        )
        if collection.count() == 0:
            collection.add(
                ids=[str(i) for i in range(len(pieces))],
                embeddings=vectors,
                metadatas=[{"label": p.label} for p in pieces],
            )
        _kept[name] = None
        _kept.move_to_end(name)
        while len(_kept) > KEEP:
            old, _ = _kept.popitem(last=False)
            store.delete_collection(old)
        return collection


def reset() -> None:
    """Drop every stored resume (used by tests)."""
    with _lock:
        if _store is not None:
            for name in list(_kept):
                _store.delete_collection(name)
        _kept.clear()
