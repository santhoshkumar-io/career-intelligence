"""Find the resume pieces closest to a question: vector search with Chroma (V7).

- The pieces come from core/pieces.py. Each one is turned into numbers (a vector) with
  OpenAI's small embedding model, once per resume per session.
- The vectors live in Chroma's in-memory client only. Nothing is written to disk, and
  everything is gone when the app stops (decision 0006).
- Chroma is given our own vectors, so it never downloads its own embedding model.
- Each browser tab has its own collections, named "{session_id}-{resume_id}", so two tabs never
  share vectors (V9, decision 0008). On every search call, collections whose session has been
  idle for more than an hour are deleted, with a hard cap of MAX_COLLECTIONS as a safety net.

V11: `prefetch` embeds a question in the background while it is being sorted; a search with
the same question then uses that vector instead of making the call again (decision 0013).

Any failure raises SearchError. The caller then falls back to the whole resume text.
Nothing here logs resume text (rule 6).
"""

import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
from typing import Any

import openai

from core import config, llm, usage
from core.pieces import Piece, cut
from core.session import IDLE_SECONDS

TOP = 3  # pieces returned per question
MAX_COLLECTIONS = 200  # safety net: the least recently used collection goes first

Embedder = Callable[[list[str]], list[list[float]]]
Clock = Callable[[], float]


class SearchError(Exception):
    """The search couldn't run. Never shown to the user: the app uses the whole text instead."""


def embed(texts: list[str]) -> list[list[float]]:
    """One OpenAI call for all the texts, on the shared client (core/llm.py)."""
    try:
        client = llm.client("upload")
    except llm.NoKey as e:
        raise SearchError("no API key") from e
    with usage.track("embed", config.EMBED_MODEL) as call:  # V12: priced and logged
        call.attempt()
        try:
            reply = client.embeddings.create(model=config.EMBED_MODEL, input=texts)
        except openai.OpenAIError as e:
            raise SearchError(type(e).__name__) from e
        call.add(reply)
    return [item.embedding for item in reply.data]


async def embed_async(texts: list[str]) -> list[list[float]]:
    """`embed` on the async client (V10: the pieces are embedded at upload, beside the forms)."""
    try:
        client = llm.async_client("upload")
    except llm.NoKey as e:
        raise SearchError("no API key") from e
    with usage.track("embed", config.EMBED_MODEL) as call:
        call.attempt()
        try:
            reply = await client.embeddings.create(model=config.EMBED_MODEL, input=texts)
        except openai.OpenAIError as e:
            raise SearchError(type(e).__name__) from e
        call.add(reply)
    return [item.embedding for item in reply.data]


MAX_PREFETCH = 20  # questions waiting for their search; the oldest goes first
_prefetch_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="prefetch")
_prefetched: OrderedDict[str, tuple[Embedder, Future]] = OrderedDict()


def prefetch(query: str) -> None:
    """Start embedding `query` now, in the background (V11). Never raises."""
    fn = embed
    # A copied context, so the call is counted and logged under the question's request id.
    future = _prefetch_pool.submit(copy_context().run, fn, [query])
    with _lock:
        _prefetched[query] = (fn, future)
        while len(_prefetched) > MAX_PREFETCH:
            _prefetched.popitem(last=False)


def _query_vector(query: str, embedder: Embedder) -> list[list[float]]:
    """The prefetched vector when there is one for this query (made by the same embedder);
    otherwise one call now. A failed prefetch is tried once more here."""
    with _lock:
        got = _prefetched.pop(query, None)
    if got is not None and got[0] is embedder:
        try:
            return got[1].result(timeout=config.TIMEOUT)
        except Exception:  # noqa: BLE001  (fall through to a fresh call)
            pass
    return embedder([query])


def needs_search(text: str, k: int = TOP) -> list[Piece] | None:
    """The pieces to embed, or None if the resume is too short to be worth searching."""
    pieces = cut(text)
    return pieces if len(pieces) > k else None


def store(session_id: str, resume_id: str, pieces: list[Piece], vectors: list[list[float]]) -> None:
    """Keep vectors made elsewhere (at upload). A later search then makes no embedding call
    for the pieces."""
    try:
        _add(session_id, resume_id, pieces, vectors)
    except Exception as e:  # Chroma or a bad vector: the question time search tries again
        raise SearchError(type(e).__name__) from e


def has(session_id: str, resume_id: str) -> bool:
    with _lock:
        return name_for(session_id, resume_id) in _kept


def top_pieces(
    session_id: str,
    resume_id: str,
    text: str,
    query: str,
    k: int = TOP,
    embedder: Embedder | None = None,
) -> list[Piece]:
    """The k pieces of this resume closest to the query, closest first."""
    embedder = embedder or embed
    pieces = cut(text)
    if len(pieces) <= k:
        return pieces  # nothing to choose between: no search, no calls
    try:
        collection = _collection(session_id, resume_id, pieces, embedder)
        found = collection.query(query_embeddings=_query_vector(query, embedder), n_results=k)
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
_kept: OrderedDict[str, str] = OrderedDict()  # collection name → session id, least recent first
_active: dict[str, float] = {}  # session id → time of its last action
clock: Clock = time.time  # tests move it


def name_for(session_id: str, resume_id: str) -> str:
    return f"{session_id}-{resume_id}"


def touch(session_id: str, now: float | None = None) -> None:
    """Record a session's latest action. The app calls this on every rerun."""
    with _lock:
        _active[session_id] = clock() if now is None else now


def _client() -> Any:
    global _store
    if _store is None:
        import chromadb  # imported here: slow to load, and only needed for open questions
        from chromadb.config import Settings

        _store = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False))
    return _store


_warming: threading.Thread | None = None


def warm_up() -> None:
    """Load Chroma in the background, once per process (V10). Loading takes about 2 s; done
    at app start, it never delays an upload."""
    global _warming
    if _warming is not None or _store is not None:
        return

    def load() -> None:
        try:
            with _lock:
                _client()
        except Exception:  # the first search will try again, and fall back if it must
            pass

    _warming = threading.Thread(target=load, name="chroma-warm-up", daemon=True)
    _warming.start()


def _sweep_locked(now: float) -> None:
    """Delete collections of sessions idle for more than an hour, then keep at most
    MAX_COLLECTIONS. Call with the lock held."""
    for name, sid in list(_kept.items()):
        if now - _active.get(sid, 0.0) > IDLE_SECONDS:
            _delete_locked(name)
    while len(_kept) > MAX_COLLECTIONS:
        _delete_locked(next(iter(_kept)))
    for sid in [s for s, t in _active.items() if now - t > IDLE_SECONDS]:
        del _active[sid]


def _delete_locked(name: str) -> None:
    _kept.pop(name, None)
    if _store is not None:
        try:
            _store.delete_collection(name)
        except Exception:  # already gone
            pass


def _collection(session_id: str, resume_id: str, pieces: list[Piece], embedder: Embedder) -> Any:
    name = name_for(session_id, resume_id)
    with _lock:
        now = clock()
        _active[session_id] = now  # a search is an action
        _sweep_locked(now)
        if name in _kept:
            _kept.move_to_end(name)
            return _client().get_collection(name)
    vectors = embedder([piece_text(p) for p in pieces])  # outside the lock: a network call
    return _add(session_id, resume_id, pieces, vectors)


def _add(session_id: str, resume_id: str, pieces: list[Piece], vectors: list[list[float]]) -> Any:
    name = name_for(session_id, resume_id)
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
        _kept[name] = session_id
        _kept.move_to_end(name)
        _active[session_id] = clock()  # storing is an action
        _sweep_locked(clock())
        return collection


def drop(session_id: str, resume_id: str) -> None:
    """Forget one resume's pieces (a replaced or rejected resume)."""
    with _lock:
        _delete_locked(name_for(session_id, resume_id))


def drop_session(session_id: str) -> None:
    """Forget everything a session stored (its tab expired)."""
    with _lock:
        for name in [n for n, sid in _kept.items() if sid == session_id]:
            _delete_locked(name)
        _active.pop(session_id, None)


def names(session_id: str | None = None) -> list[str]:
    """The collections kept, least recent first (for tests and checks)."""
    with _lock:
        return [n for n, sid in _kept.items() if session_id is None or sid == session_id]


def reset() -> None:
    """Drop every stored resume (used by tests)."""
    with _lock:
        for name in list(_kept):
            _delete_locked(name)
        _active.clear()
        _prefetched.clear()
