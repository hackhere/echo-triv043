"""Database rows → the JSON shapes in docs/API-CONTRACT.md section 4 (ItemRef, Item, Link, ...).

Every module that returns items, links or alerts builds them here, so the shapes stay identical
across documents, alerts, reviews and topics. Dates are YYYY-MM-DD; timestamps are ISO 8601 UTC.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from core import db

SOURCE_TYPES = ("meeting", "email", "report", "ticket", "postmortem", "adr", "note", "other")
ITEM_TYPES = ("decision", "discussion", "issue", "solution", "event", "project_update", "lesson", "action")
APPROVAL_STATES = ("proposed", "approved", "completed", "recommendation", "reported", "unknown")

ITEM_SELECT = """
select i.id, i.type, i.title, i.statement, i.document_id, d.title as document_title, d.project,
       d.source_date, i.effective_date, i.approval_state, i.memory_state,
       i.quote_text, i.quote_start, i.quote_end, i.quote_locator,
       i.topic_key, i.scope, i.rationale, i.alternatives, i.assumptions, i.people, i.ordinal, i.keywords
from items i join documents d on d.id = i.document_id
"""

LINK_COLUMNS = ("l.id, l.relation, l.review_state, l.src_item_id, l.dst_item_id, l.explanation, l.reason,"
                " l.reviewer, l.reviewed_at, l.effective_date, l.created_at")


def date_str(value: dt.date | str | None) -> str | None:
    if value is None:
        return None
    return value.isoformat() if isinstance(value, dt.date) else str(value)


def ts_str(value: dt.datetime | None) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=dt.timezone.utc)
    return value.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def quote(text: str, start: int | None, end: int | None, locator: str | None) -> dict[str, Any]:
    return {"text": text, "start": start, "end": end, "locator": locator}


def item_ref(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"], "type": r["type"], "title": r["title"], "statement": r["statement"],
        "document_id": r["document_id"], "document_title": r["document_title"], "project": r["project"],
        "source_date": date_str(r["source_date"]), "effective_date": date_str(r["effective_date"]),
        "approval_state": r["approval_state"], "memory_state": r["memory_state"],
        "quote": quote(r["quote_text"], r["quote_start"], r["quote_end"], r["quote_locator"]),
    }


def item(r: dict[str, Any]) -> dict[str, Any]:
    return {
        **item_ref(r),
        "topic_key": r["topic_key"], "scope": r["scope"], "rationale": r["rationale"],
        "alternatives": list(r["alternatives"] or []), "assumptions": list(r["assumptions"] or []),
        "people": list(r["people"] or []),
    }


def link(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": r["id"], "relation": r["relation"], "review_state": r["review_state"],
        "src_item_id": r["src_item_id"], "dst_item_id": r["dst_item_id"],
        "explanation": r["explanation"], "reason": r["reason"], "reviewer": r["reviewer"],
        "reviewed_at": ts_str(r["reviewed_at"]), "effective_date": date_str(r["effective_date"]),
    }


def fetch_items(ids: list[str] | tuple[str, ...]) -> dict[str, dict[str, Any]]:
    """Item rows by id (rows, not yet converted), in one query."""
    if not ids:
        return {}
    rows = db.fetch_all(ITEM_SELECT + " where i.id = any(%s)", (list(ids),))
    return {r["id"]: r for r in rows}


def document_items(document_id: str) -> list[dict[str, Any]]:
    rows = db.fetch_all(ITEM_SELECT + " where i.document_id = %s order by i.ordinal", (document_id,))
    return [item(r) for r in rows]


ALERT_SELECT = """
select a.id, a.kind, a.strength, a.review_status, a.created_at, a.trigger_document_id, a.trigger_item_id,
       a.prior_item_id, a.why_relevant, a.scope_match, a.assumptions, a.next_check, a.review_link_id,
       a.trigger_quote_text, a.trigger_quote_start, a.trigger_quote_end, a.trigger_quote_locator,
       td.title as trigger_document_title, ti.title as trigger_item_title
  from alerts a
  join documents td on td.id = a.trigger_document_id
  left join items ti on ti.id = a.trigger_item_id
"""


def alert(r: dict[str, Any], prior: dict[str, Any]) -> dict[str, Any]:
    """An alert row (ALERT_SELECT) plus its prior item row → the contract's Alert."""
    return {
        "id": r["id"], "kind": r["kind"], "strength": r["strength"], "review_status": r["review_status"],
        "created_at": ts_str(r["created_at"]),
        "trigger": {
            "document_id": r["trigger_document_id"], "document_title": r["trigger_document_title"],
            "item_title": r["trigger_item_title"],
            "quote": quote(r["trigger_quote_text"], r["trigger_quote_start"], r["trigger_quote_end"],
                           r["trigger_quote_locator"]),
        },
        "prior": item_ref(prior), "why_relevant": r["why_relevant"], "scope_match": r["scope_match"],
        "assumptions": list(r["assumptions"] or []), "next_check": r["next_check"],
        "review_link_id": r["review_link_id"],
    }


def fetch_alerts(where: str = "", params: Any = None, order: str = "a.created_at desc, a.id") -> list[dict[str, Any]]:
    rows = db.fetch_all(ALERT_SELECT + (f" where {where}" if where else "") + f" order by {order}", params)
    priors = fetch_items(list({r["prior_item_id"] for r in rows}))
    return [alert(r, priors[r["prior_item_id"]]) for r in rows if r["prior_item_id"] in priors]
