"""B4 · Reading and deleting stored documents (contract endpoints 4, 5 and 7).

list_documents  → DocumentSummary[] sorted by source_date, newest first
search_documents → documents matching words, best first, each with a snippet and the facts that matched
get_document    → DocumentDetail: source text, items and related items in other documents
delete_document → removes the document with its chunks, items, links and alerts
"""
from __future__ import annotations

import re
from typing import Any

from core import crypto, db, guide, memory, records, search, vectors
from core.errors import EchoError

SUMMARY_SELECT = """
select d.id, d.title, d.source_type, d.project, d.source_date, d.ingested_at, d.status,
       d.discovery_status, d.summary,
       (select count(*) from items i where i.document_id = d.id)::int as item_count,
       (select count(*) from alerts a where a.trigger_document_id = d.id
                                        and a.review_status <> 'dismissed')::int as alert_count
from documents d
"""


def _summary(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"], "title": r["title"], "source_type": r["source_type"], "project": r["project"],
        "source_date": records.date_str(r["source_date"]), "ingested_at": records.ts_str(r["ingested_at"]),
        "status": r["status"], "discovery_status": r["discovery_status"], "summary": r["summary"],
        "item_count": r["item_count"], "alert_count": r["alert_count"],
    }


def list_documents(project: str | None = None, source_type: str | None = None,
                   status: str | None = None) -> list[dict[str, Any]]:
    where, params = [], []
    for column, value in (("project", project), ("source_type", source_type), ("status", status)):
        if value:
            where.append(f"d.{column} = %s")
            params.append(value)
    sql = SUMMARY_SELECT + (" where " + " and ".join(where) if where else "")
    sql += " order by d.source_date desc nulls last, d.ingested_at desc"
    return [_summary(r) for r in db.fetch_all(sql, params)]


MAX_SEARCH_RESULTS = 20
SNIPPET_CHARS = 240
_STOP = frozenset("the a an and or of to in on for with about from by is are was were be what which who how why when "
                  "do does did we our us you your it this that these those".split())


def query_terms(q: str) -> list[str]:
    """The words worth highlighting: three letters or more, not common little words."""
    seen: list[str] = []
    for w in re.findall(r"[\w][\w.-]*", q.lower()):
        if (len(w) >= 3 or w.isdigit()) and w not in _STOP and w not in seen:
            seen.append(w)
    return seen


def snippet(text: str, terms: list[str]) -> str:
    """About 240 characters of text around the first query word, cut at word boundaries."""
    low, at = text.lower(), -1
    for t in terms:
        i = low.find(t)
        if i >= 0 and (at < 0 or i < at):
            at = i
    start = 0 if at < 80 else text.rfind(" ", 0, at - 60) + 1
    end = start + SNIPPET_CHARS
    if end < len(text):
        end = max(text.rfind(" ", start, end), start + SNIPPET_CHARS // 2)
    out = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + out + ("…" if end < len(text) else "")


def _stem(term: str) -> str:
    """A rough stem so "timezones", "fixing" and "decided" also find "timezone", "fix" and "decide"."""
    for suffix in ("ing", "ies", "es", "ed", "s"):
        if term.endswith(suffix) and len(term) - len(suffix) >= 4:
            return term[: -len(suffix)]
    return term


def _mentions(text: str | None, stems: list[str]) -> bool:
    low = (text or "").lower()
    return any(s in low for s in stems)


def search_documents(q: str) -> list[dict[str, Any]]:
    """Library search: documents ranked by the same hybrid search Ask uses (full text and trigram over the
    text with its title and project, plus the recorded facts), title matches first. A document is listed
    only when its title, a passage or a recorded fact really contains one of the words: questions about
    meaning belong to Ask. No model call."""
    q = " ".join((q or "").split())[:200]
    if not q:
        return []
    terms = query_terms(q) or [q.lower()]
    stems = [_stem(t) for t in terms]
    summaries = {d["id"]: d for d in list_documents()}
    titled = [i for i, d in summaries.items() if all(s in d["title"].lower() for s in stems)]
    order: list[str] = list(titled)
    best: dict[str, dict[str, Any]] = {}
    for h in search.search_chunks(q, k=60):
        doc = h["document_id"]
        if doc not in best and _mentions(h["text"], stems):
            best[doc] = h
            if doc not in order:
                order.append(doc)
    facts: dict[str, list[dict[str, str]]] = {}
    for it in search.search_items(q, k=12):
        if not _mentions(" ".join(str(it.get(k) or "") for k in ("title", "statement", "keywords")), stems):
            continue
        bucket = facts.setdefault(it["document_id"], [])
        if len(bucket) < 2:
            bucket.append({"type": it["type"], "title": it["title"]})
        if it["document_id"] not in order:
            order.append(it["document_id"])
    results = []
    for doc_id in order:
        d = summaries.get(doc_id)
        if d is None:
            continue
        h = best.get(doc_id)
        results.append({
            "document": d,
            "match": "title" if doc_id in titled else "text" if h else "facts",
            "snippet": snippet(h["text"], stems) if h else (d["summary"] or ""),
            "facts": facts.get(doc_id, []),
        })
    return results[:MAX_SEARCH_RESULTS]


def _related(document_id: str) -> list[dict[str, Any]]:
    rows = db.fetch_all(
        f"""select {records.LINK_COLUMNS}, si.document_id as src_doc, di.document_id as dst_doc
              from links l
              join items si on si.id = l.src_item_id
              join items di on di.id = l.dst_item_id
             where (si.document_id = %s or di.document_id = %s) and si.document_id <> di.document_id
               and l.review_state <> 'dismissed'
             order by l.created_at""",
        (document_id, document_id),
    )
    pairs = [(r, r["src_item_id"] if r["src_doc"] == document_id else r["dst_item_id"],
              r["dst_item_id"] if r["src_doc"] == document_id else r["src_item_id"]) for r in rows]
    others = records.fetch_items([other for _, _, other in pairs])
    return [{"link": records.link(r), "this_item_id": this, "other": records.item_ref(others[other])}
            for r, this, other in pairs if other in others]


def get_document(document_id: str) -> dict[str, Any]:
    if document_id == guide.GUIDE_ID:   # the built-in user guide, not stored in the database
        return guide.detail()
    row = db.fetch_one(SUMMARY_SELECT + " where d.id = %s", (document_id,))
    if row is None:
        raise EchoError("not_found", f"No document with id {document_id}.")
    extra = db.fetch_one("select source_text, error from documents where id = %s", (document_id,)) or {}
    return {
        **_summary(row),
        "source_text": crypto.decrypt(extra.get("source_text", ""), "documents.source_text"), "error": extra.get("error"),
        "items": records.document_items(document_id),
        "related": _related(document_id),
    }


def delete_document(document_id: str) -> None:
    """Remove a document with its chunks, items, links and alerts (foreign keys cascade).
    Deleting never marks anything superseded; states are re-derived from the links that remain."""
    with db.transaction() as cur:
        cur.execute("delete from documents where id = %s", (document_id,))
        if not cur.rowcount:
            raise EchoError("not_found", f"No document with id {document_id}.")
        memory.repair_states(cur)
    vectors.delete_document(document_id)
