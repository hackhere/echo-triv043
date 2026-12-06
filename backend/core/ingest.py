"""B4 · Upload pipeline, run synchronously inside the request.

parse → duplicate check (content hash, 409 duplicate) → chunk → extract (one Adaption call)
→ save in one transaction → Echo discovery (B7). Returns UploadResponse from the contract:
the stored document, its alerts, warnings and per-step timings (parse, extract, embed = 0, discover).

  - Nothing is stored if parsing or extraction fails, so the same upload can simply be retried.
  - If discovery fails, the document is still saved, with discovery_status = "failed"
    (the UI then offers "Retry Echo check", endpoint 8).
  - Demo documents keep readable ids: a text identical to a file in data/manifest.json gets that
    file's id (D04, L1, ...). Anything else gets doc_<random>.

Status: built.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import pathlib
import time
from functools import lru_cache
from typing import Any

import psycopg

from core import crypto, db, discover, documents, llm, memory, vectors
from core.chunk import chunk_text
from core.errors import EchoError
from core.extract import extract_items
from core.parse import MAX_FILE_TEXT_CHARS, MAX_TEXT_CHARS, ParsedText, parse_paste, parse_upload
from core.records import SOURCE_TYPES

log = logging.getLogger("echo.ingest")
DATA_DIR = pathlib.Path(__file__).resolve().parents[2] / "data"
MAX_TOPICS_IN_PROMPT = 100


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def fixture_ids() -> dict[str, str]:
    """content hash → readable id for the demo documents listed in data/manifest.json."""
    out: dict[str, str] = {}
    try:
        manifest = json.loads((DATA_DIR / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return out
    for doc in manifest.get("documents", []):
        path = DATA_DIR / doc.get("file", "")
        if not doc.get("title") or not path.is_file():
            continue
        try:
            out[content_hash(parse_upload(path.name, path.read_bytes()).text)] = doc["id"]
        except Exception as exc:  # a broken fixture must never block real uploads
            log.warning("fixture %s could not be parsed: %s", doc.get("id"), exc)
    return out


def _validate(title: str, source_type: str, project: str, source_date: str | None) -> tuple[str, str, str, str | None]:
    title, project = (title or "").strip(), (project or "").strip()
    if not title or len(title) > 200:
        raise EchoError("bad_request", "title is required (at most 200 characters).")
    if source_type not in SOURCE_TYPES:
        raise EchoError("bad_request", f"source_type must be one of: {', '.join(SOURCE_TYPES)}.")
    if not project or len(project) > 60:
        raise EchoError("bad_request", "project is required (at most 60 characters).")
    if source_date:
        try:
            source_date = dt.date.fromisoformat(source_date.strip()).isoformat()
        except ValueError as exc:
            raise EchoError("bad_request", "source_date must be a date in YYYY-MM-DD form.") from exc
    return title, source_type, project, source_date or None


def _existing_id(digest: str) -> str | None:
    row = db.fetch_one("select id from documents where content_hash = %s", (digest,))
    return row["id"] if row else None


def _duplicate(existing: str) -> EchoError:
    return EchoError("duplicate", "This content is already in memory.", {"existing_document_id": existing})


def _new_document_id(digest: str) -> str:
    fixture = fixture_ids().get(digest)
    if fixture and not db.fetch_one("select 1 as x from documents where id = %s", (fixture,)):
        return fixture
    return db.new_id("doc")


def existing_topics() -> list[tuple[str, str, str, str]]:
    """(topic_key, example item title, project, scope) for every topic in memory, newest first."""
    rows = db.fetch_all(
        """select topic_key, title, project, scope from (
             select distinct on (i.topic_key) i.topic_key, i.title, d.project, i.scope,
                    coalesce(i.effective_date, d.source_date) as at
               from items i join documents d on d.id = i.document_id
              where i.topic_key is not null
              order by i.topic_key, coalesce(i.effective_date, d.source_date) desc nulls last) t
           order by at desc nulls last limit %s""",
        (MAX_TOPICS_IN_PROMPT,),
    )
    return [(r["topic_key"], r["title"], r["project"], r["scope"] or "") for r in rows]


def chunk_context(title: str, project: str) -> str:
    """Searched with every chunk of the document (chunks.context), never shown: a section such as
    "Fix" rarely repeats the service or incident name that a question uses."""
    return " ".join(" ".join(x.split()) for x in (title, project) if x and x.strip())


SOURCE_FIELD = "documents.source_text"   # encrypted at rest (core/crypto.py)


def _save(doc_id: str, digest: str, parsed: ParsedText, meta: tuple[str, str, str, str | None],
          summary: str, chunks: list, items: list[dict[str, Any]], warnings: list[str]) -> None:
    title, source_type, project, source_date = meta
    with db.transaction() as cur:
        cur.execute(
            """insert into documents (id, title, source_type, project, source_date, content_hash, source_text,
                                      page_starts, summary, status, discovery_status, warnings)
               values (%s,%s,%s,%s,%s,%s,%s,%s,%s,'ready','skipped',%s)""",
            (doc_id, title, source_type, project, source_date, digest, crypto.encrypt(parsed.text, SOURCE_FIELD),
             parsed.page_starts or [], summary or None, warnings),
        )
        chunk_ids = {c.index: f"ch_{doc_id}_{c.index + 1}" for c in chunks}
        context = chunk_context(title, project)
        cur.executemany(   # executemany pipelines the rows: one round trip instead of one per row
            "insert into chunks (id, document_id, ordinal, text, context, locator, start_offset, end_offset)"
            " values (%s,%s,%s,%s,%s,%s,%s,%s)",
            [(chunk_ids[c.index], doc_id, c.index, c.text, context, c.locator, c.start, c.end) for c in chunks],
        )
        if items:
            cur.executemany(
                """insert into items (id, document_id, chunk_id, ordinal, type, topic_key, scope, title, statement,
                                      rationale, alternatives, assumptions, people, effective_date, approval_state,
                                      memory_state, quote_text, quote_start, quote_end, quote_locator, keywords)
                   values (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                [(f"it_{doc_id}_{n}", doc_id, chunk_ids.get(it["chunk_index"]), n, it["type"], it["topic_key"],
                  it["scope"], it["title"], it["statement"], it["rationale"], json.dumps(it["alternatives"]),
                  json.dumps(it["assumptions"]), it["people"], it["effective_date"], it["approval_state"],
                  memory.initial_state(it["type"], it["approval_state"]),
                  it["quote_text"], it["quote_start"], it["quote_end"], it["quote_locator"], it.get("keywords", ""))
                 for n, it in enumerate(items, start=1)],
            )


def run_discovery(doc_id: str) -> tuple[list[dict[str, Any]], str]:
    """Run Echo discovery for a stored document and record the outcome. Never raises for
    provider problems: the document stays saved and discovery_status says what happened."""
    has_items = db.fetch_one("select count(*)::int as n from items where document_id = %s", (doc_id,))
    if not has_items or not has_items["n"]:
        alerts, status = [], "skipped"
    else:
        try:
            alerts, status = discover.discover_for_document(doc_id), "done"
        except (llm.ProviderBusy, llm.ProviderRejected, llm.BadModelOutput) as exc:
            log.warning("discovery for %s failed: %s", doc_id, exc)
            alerts, status = [], "failed"
        except Exception:
            log.exception("discovery for %s crashed", doc_id)
            alerts, status = [], "failed"
    db.fetch_one("update documents set discovery_status = %s where id = %s returning id", (status, doc_id))
    return alerts, status


def ingest_document(*, title: str, source_type: str, project: str, source_date: str | None = None,
                    text: str | None = None, filename: str | None = None, data: bytes | None = None,
                    from_file: bool = False) -> dict[str, Any]:
    """Store one document from an uploaded file (filename + data) or pasted text. from_file: the text
    came out of an uploaded file (an email or transcript), so the file text limit applies, not the paste one."""
    meta = _validate(title, source_type, project, source_date)
    has_text = bool(text and text.strip())
    if data is None and not has_text:
        raise EchoError("bad_request", "Send a file or paste some text.")
    if data is not None and has_text:
        raise EchoError("bad_request", "Send either a file or pasted text, not both.")
    t0 = time.monotonic()
    parsed = (parse_upload(filename or "upload.txt", data) if data is not None
              else parse_paste(text or "", MAX_FILE_TEXT_CHARS if from_file else MAX_TEXT_CHARS))
    digest = content_hash(parsed.text)
    if existing := _existing_id(digest):
        raise _duplicate(existing)
    doc_id = _new_document_id(digest)
    chunks = chunk_text(parsed.text, parsed.page_starts or None)
    t_parse = time.monotonic()

    extraction = extract_items(parsed.text, chunks, title=meta[0], source_type=meta[1], project=meta[2],
                               source_date=meta[3], existing_topics=existing_topics(),
                               page_starts=parsed.page_starts or None, document_id=doc_id)
    t_extract = time.monotonic()

    warnings = extraction.warnings
    try:
        _save(doc_id, digest, parsed, meta, extraction.summary, chunks, extraction.items, warnings)
    except psycopg.errors.UniqueViolation as exc:   # the same text uploaded twice at the same moment
        if existing := _existing_id(digest):
            raise _duplicate(existing) from exc
        raise

    t_saved = time.monotonic()
    vectors.index_document(doc_id)        # before discovery, so discovery can search by meaning too
    t_embed = time.monotonic()
    alerts, _ = run_discovery(doc_id)
    t_discover = time.monotonic()
    timings = {"parse": _ms(t0, t_parse), "extract": _ms(t_parse, t_extract), "embed": _ms(t_saved, t_embed),
               "discover": _ms(t_embed, t_discover)}
    db.fetch_one("update documents set timings_ms = %s::jsonb where id = %s returning id", (json.dumps(timings), doc_id))
    return {"document": documents.get_document(doc_id), "alerts": alerts, "warnings": warnings, "timings_ms": timings}


def _ms(a: float, b: float) -> int:
    return int((b - a) * 1000)
