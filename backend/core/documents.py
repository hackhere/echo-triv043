"""B4 · Reading and deleting stored documents (contract endpoints 4, 5 and 7).

list_documents  → DocumentSummary[] sorted by source_date, newest first
get_document    → DocumentDetail: source text, items and related items in other documents
delete_document → removes the document with its chunks, items, links and alerts
"""
from __future__ import annotations

from typing import Any

from core import db, memory, records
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
    row = db.fetch_one(SUMMARY_SELECT + " where d.id = %s", (document_id,))
    if row is None:
        raise EchoError("not_found", f"No document with id {document_id}.")
    extra = db.fetch_one("select source_text, error from documents where id = %s", (document_id,)) or {}
    return {
        **_summary(row),
        "source_text": extra.get("source_text", ""), "error": extra.get("error"),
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
