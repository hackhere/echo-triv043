"""Meaning-based search with Qdrant: a vector for every passage (chunk) and every fact (item).

Postgres stays the source of truth (documents, facts, links, history). Qdrant holds a copy of
each chunk and item as an embedding, so search also finds text that says the same thing in
other words ("messages land in the junk folder" for "emails going to spam"). search.py merges
the Qdrant ranking with the Postgres word and fuzzy rankings by reciprocal rank fusion.

Embeddings are made locally with fastembed (BAAI/bge-small-en-v1.5, 384 numbers per text,
about 10 ms per question on a CPU, no credits): Adaption has no embeddings endpoint.

Where Qdrant runs (QDRANT_URL):
  - a Qdrant Cloud URL (+ QDRANT_API_KEY): a persistent cluster;
  - empty or "local": Qdrant runs inside the app, in memory, rebuilt from Postgres at start-up
    (about 1 ms per search: no network hop);
  - "off": no vector search; Echo uses the Postgres rankings only.

Vector search never breaks a request: any Qdrant or model problem is logged and the search
continues without the vector ranking. At start-up, sync() creates the collections and indexes
every document Postgres has that Qdrant does not (the whole memory on a fresh cluster).
"""
from __future__ import annotations

import logging
import threading
import time
import uuid
from functools import lru_cache
from typing import Any

from core import db
from core.config import get_settings

log = logging.getLogger("echo.vectors")

MODEL = "BAAI/bge-small-en-v1.5"
DIM = 384
CHUNKS = "echo_chunks"
ITEMS = "echo_items"
_ready = threading.Event()


def enabled() -> bool:
    return get_settings().qdrant_url.lower() != "off"


def cloud() -> bool:
    url = get_settings().qdrant_url
    return bool(url) and url.lower() not in ("off", "local")


def ready() -> bool:
    """True once the collections exist and the embedding model is loaded."""
    return _ready.is_set()


@lru_cache(maxsize=1)
def client():
    from qdrant_client import QdrantClient
    s = get_settings()
    if cloud():
        return QdrantClient(url=s.qdrant_url, api_key=s.qdrant_api_key or None, timeout=10)
    return QdrantClient(location=":memory:")


@lru_cache(maxsize=1)
def model():
    from fastembed import TextEmbedding
    return TextEmbedding(MODEL)


def point_id(row_id: str) -> str:
    """Qdrant ids must be numbers or UUIDs: a stable UUID from our chunk or item id."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "echo:" + row_id))


def embed_passages(texts: list[str]) -> list[list[float]]:
    return [v.tolist() for v in model().embed(texts)]


def embed_query(text: str) -> list[float]:
    return next(iter(model().query_embed([text]))).tolist()


def ensure_collections() -> None:
    from qdrant_client import models
    c = client()
    for name in (CHUNKS, ITEMS):
        if not c.collection_exists(name):
            c.create_collection(name, vectors_config=models.VectorParams(size=DIM, distance=models.Distance.COSINE))
            try:
                c.create_payload_index(name, "document_id", field_schema=models.PayloadSchemaType.KEYWORD)
            except Exception:   # in-memory Qdrant has no payload indexes; filters still work
                pass


def _rows(document_ids: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    chunks = db.fetch_all("select c.id, c.document_id, c.search_text as text from chunks c"
                          " where c.document_id = any(%s)", (document_ids,))
    items = db.fetch_all("select i.id, i.document_id, i.search_text as text from items i"
                         " where i.document_id = any(%s)", (document_ids,))
    return chunks, items


def _upsert(name: str, rows: list[dict[str, Any]]) -> None:
    from qdrant_client import models
    if not rows:
        return
    vectors = embed_passages([r["text"] for r in rows])
    client().upsert(name, points=[models.PointStruct(id=point_id(r["id"]), vector=v,
                                                     payload={"id": r["id"], "document_id": r["document_id"]})
                                  for r, v in zip(rows, vectors)], wait=True)


def index_documents(document_ids: list[str]) -> int:
    """Embed and store the chunks and items of these documents. Returns how many vectors were written."""
    if not document_ids:
        return 0
    chunks, items = _rows(document_ids)
    _upsert(CHUNKS, chunks)
    _upsert(ITEMS, items)
    return len(chunks) + len(items)


def index_document(document_id: str) -> int:
    """Called right after a document is saved. Never raises: search falls back to Postgres only."""
    if not enabled() or not ready():
        return 0
    try:
        return index_documents([document_id])
    except Exception as exc:
        log.warning("could not index %s in Qdrant: %s", document_id, type(exc).__name__)
        return 0


def delete_document(document_id: str) -> None:
    if not enabled() or not ready():
        return
    from qdrant_client import models
    selector = models.FilterSelector(filter=models.Filter(must=[
        models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))]))
    try:
        for name in (CHUNKS, ITEMS):
            client().delete(name, points_selector=selector, wait=True)
    except Exception as exc:
        log.warning("could not delete %s from Qdrant: %s", document_id, type(exc).__name__)


def nearest(name: str, vector: list[float], k: int, exclude_document_id: str | None = None) -> list[str]:
    """Ids of the k nearest chunks or items, best first. [] if Qdrant is off, not ready or failing."""
    if not enabled() or not ready():
        return []
    from qdrant_client import models
    flt = None
    if exclude_document_id:
        flt = models.Filter(must_not=[models.FieldCondition(key="document_id",
                                                            match=models.MatchValue(value=exclude_document_id))])
    try:
        hits = client().query_points(name, query=vector, limit=k, query_filter=flt, with_payload=["id"]).points
    except Exception as exc:
        log.warning("Qdrant search failed: %s", type(exc).__name__)
        return []
    return [h.payload["id"] for h in hits]


def indexed_document_ids() -> set[str]:
    out: set[str] = set()
    offset = None
    while True:
        points, offset = client().scroll(CHUNKS, limit=1000, offset=offset, with_payload=["document_id"],
                                         with_vectors=False)
        out.update(p.payload["document_id"] for p in points)
        if offset is None:
            return out


def sync() -> dict[str, Any]:
    """Create the collections, load the model and index every ready document Qdrant is missing.
    Runs in a background thread at start-up; search works without vectors until it is done."""
    t0 = time.monotonic()
    ensure_collections()
    model()
    have = indexed_document_ids()
    want = [r["id"] for r in db.fetch_all("select id from documents where status = 'ready'")]
    missing = [d for d in want if d not in have]
    written = index_documents(missing)
    _ready.set()
    took = int((time.monotonic() - t0) * 1000)
    log.info("Qdrant ready: %d documents indexed now (%d vectors), %d already there, %d ms",
             len(missing), written, len(have), took)
    return {"indexed_now": len(missing), "vectors_written": written, "already_indexed": len(have), "ms": took}


def start_background_sync() -> None:
    if not enabled():
        log.info("Qdrant vector search is off (QDRANT_URL=off)")
        return

    def run() -> None:
        try:
            sync()
        except Exception:
            log.exception("Qdrant start-up sync failed; search uses Postgres only")

    threading.Thread(target=run, name="qdrant-sync", daemon=True).start()


def status() -> dict[str, Any]:
    mode = "off" if not enabled() else ("cloud" if cloud() else "in-app")
    return {"mode": mode, "ready": ready(), "model": MODEL if enabled() else None}
