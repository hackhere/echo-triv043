"""B8 · Organizational memory over time: decision history, reviews, stats and gaps.

memory_state rules (docs/API-CONTRACT.md section 5.2). Only this module sets memory_state.
  - A new decision recorded as approved starts as "current"; every other item is "none".
  - When Echo discovery (B7) finds that a new item may replace a current decision in the same
    scope, open_review() marks the new item "pending_review" and opens a pending
    possible_conflict link (src = new, dst = old). The older decision stays current:
    uploading never changes a decision on its own.
  - Review actions on a pending link (apply_review):
      confirm_supersede  link becomes a confirmed "supersedes"; newer item current, older superseded
      keep_current       link confirmed as reviewed; older stays current, newer drops to "none"
      not_related        link dismissed; newer item goes back to its initial state
    Each review stores reason, reviewer, review time and effective date.
  - An item is superseded only while a confirmed "supersedes" link points at it
    (repair_states() re-derives this after deletes).

Status: built.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from core import crypto, db, records
from core.errors import EchoError

REVIEW_ACTIONS = ("confirm_supersede", "keep_current", "not_related")
TIMELINE_TYPES = ("decision", "discussion", "issue", "solution", "event", "project_update", "lesson")


def initial_state(item_type: str, approval_state: str) -> str:
    return "current" if item_type == "decision" and approval_state == "approved" else "none"


# ---------------------------------------------------------------- links (used by discovery)
def open_review(cur: Any, new_item_id: str, old_item_id: str, explanation: str, link_id: str) -> str:
    """Inside a transaction: open (or reuse) a pending review that `new` may replace `old`."""
    cur.execute(
        """insert into links (id, src_item_id, dst_item_id, relation, explanation, review_state)
           values (%s, %s, %s, 'possible_conflict', %s, 'pending')
           on conflict (src_item_id, dst_item_id, relation) do nothing returning id""",
        (link_id, new_item_id, old_item_id, explanation),
    )
    row = cur.fetchone()
    if row is None:
        cur.execute("select id from links where src_item_id = %s and dst_item_id = %s and relation = 'possible_conflict'",
                    (new_item_id, old_item_id))
        row = cur.fetchone()
    cur.execute("update items set memory_state = 'pending_review' where id = %s and memory_state <> 'superseded'",
                (new_item_id,))
    return row["id"]


def add_link(cur: Any, src_item_id: str, dst_item_id: str, relation: str, explanation: str, link_id: str) -> str:
    """Inside a transaction: an informational link (review_state auto), reused if it exists."""
    cur.execute(
        """insert into links (id, src_item_id, dst_item_id, relation, explanation, review_state)
           values (%s, %s, %s, %s, %s, 'auto')
           on conflict (src_item_id, dst_item_id, relation) do nothing returning id""",
        (link_id, src_item_id, dst_item_id, relation, explanation),
    )
    row = cur.fetchone()
    if row is None:
        cur.execute("select id from links where src_item_id = %s and dst_item_id = %s and relation = %s",
                    (src_item_id, dst_item_id, relation))
        row = cur.fetchone()
    return row["id"]


def repair_states(cur: Any) -> None:
    """After deletes: make memory_state agree with the links that remain.
    superseded with no confirmed supersedes link → current;
    pending_review with no pending link from it → its initial state."""
    cur.execute(
        """update items i set memory_state = 'current'
            where i.memory_state = 'superseded'
              and not exists (select 1 from links l where l.dst_item_id = i.id
                              and l.relation = 'supersedes' and l.review_state = 'confirmed')""")
    cur.execute(
        """update items i
              set memory_state = case when i.type = 'decision' and i.approval_state = 'approved'
                                      then 'current' else 'none' end
            where i.memory_state = 'pending_review'
              and not exists (select 1 from links l where l.src_item_id = i.id and l.review_state = 'pending')""")


# ---------------------------------------------------------------- reviews
def _review(link: dict[str, Any], items: dict[str, dict[str, Any]]) -> dict[str, Any]:
    return {
        "link_id": link["id"], "relation": link["relation"], "review_state": link["review_state"],
        "explanation": link["explanation"], "created_at": records.ts_str(link["created_at"]),
        "old_item": records.item_ref(items[link["dst_item_id"]]),
        "new_item": records.item_ref(items[link["src_item_id"]]),
        "reason": link["reason"], "reviewer": link["reviewer"],
        "reviewed_at": records.ts_str(link["reviewed_at"]), "effective_date": records.date_str(link["effective_date"]),
    }


def _reviews(where: str, params: Any) -> list[dict[str, Any]]:
    links = db.fetch_all(f"select {records.LINK_COLUMNS} from links l where {where} order by l.created_at desc", params)
    items = records.fetch_items(list({i for lk in links for i in (lk["src_item_id"], lk["dst_item_id"])}))
    return [_review(lk, items) for lk in links if lk["src_item_id"] in items and lk["dst_item_id"] in items]


def list_reviews(state: str = "pending") -> list[dict[str, Any]]:
    """Links that need or had a person's review (auto links are not reviews)."""
    if state == "all":
        return _reviews("l.review_state <> 'auto'", None)
    if state not in ("pending", "confirmed", "dismissed"):
        raise EchoError("bad_request", "state must be pending, confirmed, dismissed or all.")
    return _reviews("l.review_state = %s", (state,))


def apply_review(link_id: str, action: str, reason: str, reviewer: str, effective_date: str | None) -> dict[str, Any]:
    if action not in REVIEW_ACTIONS:
        raise EchoError("bad_request", f"action must be one of: {', '.join(REVIEW_ACTIONS)}.")
    reason, reviewer = (reason or "").strip(), (reviewer or "").strip()
    if not reason or len(reason) > 500:
        raise EchoError("bad_request", "reason is required (at most 500 characters).")
    if not reviewer or len(reviewer) > 80:
        raise EchoError("bad_request", "reviewer is required (at most 80 characters).")
    if effective_date:
        try:
            effective_date = dt.date.fromisoformat(effective_date.strip()).isoformat()
        except ValueError as exc:
            raise EchoError("bad_request", "effective_date must be a date in YYYY-MM-DD form.") from exc

    with db.transaction() as cur:
        cur.execute("select id, src_item_id, dst_item_id, review_state from links where id = %s for update", (link_id,))
        link = cur.fetchone()
        if link is None:
            raise EchoError("not_found", f"No review with id {link_id}.")
        if link["review_state"] != "pending":
            raise EchoError("bad_request", f"This review is already {link['review_state']}.")
        new, old = link["src_item_id"], link["dst_item_id"]
        common = (reason, reviewer, effective_date, link_id)
        if action == "confirm_supersede":
            cur.execute("""update links set relation = 'supersedes', review_state = 'confirmed', reason = %s,
                           reviewer = %s, reviewed_at = now(), effective_date = %s where id = %s""", common)
            cur.execute("update items set memory_state = 'superseded' where id = %s", (old,))
            cur.execute("update items set memory_state = 'current' where id = %s", (new,))
        else:
            state = "confirmed" if action == "keep_current" else "dismissed"
            cur.execute(f"""update links set review_state = '{state}', reason = %s, reviewer = %s,
                            reviewed_at = now(), effective_date = %s where id = %s""", common)
            cur.execute(
                """update items i set memory_state = case
                         when %s = 'keep_current' then 'none'
                         when i.type = 'decision' and i.approval_state = 'approved' then 'current'
                         else 'none' end
                    where i.id = %s and i.memory_state = 'pending_review'
                      and not exists (select 1 from links l where l.src_item_id = i.id and l.review_state = 'pending')""",
                (action, new))
    return _reviews("l.id = %s", (link_id,))[0]


# ---------------------------------------------------------------- topics (decision history)
def topic_label(topic_key: str) -> str:
    words = topic_key.replace("-", " ").strip()
    return words[:1].upper() + words[1:]


def _topic(topic_key: str, rows: list[dict[str, Any]], links: list[dict[str, Any]], pending: int) -> dict[str, Any]:
    rows = sorted(rows, key=lambda r: (str(r["effective_date"] or r["source_date"] or ""), r["document_id"], r["ordinal"]))
    projects = {r["project"] for r in rows}
    current = [r for r in rows if r["memory_state"] == "current" and r["type"] == "decision"]
    ids = {r["id"] for r in rows}
    return {
        "topic_key": topic_key, "label": topic_label(topic_key),
        "project": projects.pop() if len(projects) == 1 else None,
        "current_item_id": current[-1]["id"] if current else None,
        "pending_review_count": pending,
        "timeline": [{"item": records.item_ref(r),
                      "links": [records.link(lk) for lk in links
                                if r["id"] in (lk["src_item_id"], lk["dst_item_id"])
                                and (lk["src_item_id"] in ids or lk["dst_item_id"] in ids)]}
                     for r in rows],
    }


def _topics(topic_keys: list[str] | None) -> list[dict[str, Any]]:
    where = "i.topic_key is not null and i.type = any(%s)"
    params: list[Any] = [list(TIMELINE_TYPES)]
    if topic_keys is not None:
        where += " and i.topic_key = any(%s)"
        params.append(topic_keys)
    rows = db.fetch_all(records.ITEM_SELECT + f" where {where}", params)
    by_topic: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_topic.setdefault(r["topic_key"], []).append(r)
    ids = [r["id"] for r in rows]
    links = db.fetch_all(f"select {records.LINK_COLUMNS} from links l where (l.src_item_id = any(%s) or l.dst_item_id = any(%s))"
                         " and l.review_state <> 'dismissed' order by l.created_at", (ids, ids)) if ids else []
    topic_of = {r["id"]: r["topic_key"] for r in rows}
    out = []
    for key, items in by_topic.items():
        mine = [lk for lk in links if topic_of.get(lk["src_item_id"]) == key or topic_of.get(lk["dst_item_id"]) == key]
        pending = sum(1 for lk in mine if lk["review_state"] == "pending")
        out.append(_topic(key, items, mine, pending))
    return out


def list_topics() -> list[dict[str, Any]]:
    """Topics with history: at least two timeline items, or a decision. Most recently active first."""
    topics = [t for t in _topics(None)
              if len(t["timeline"]) > 1 or any(e["item"]["type"] == "decision" for e in t["timeline"])]
    last = lambda t: max(str(e["item"]["effective_date"] or e["item"]["source_date"] or "") for e in t["timeline"])  # noqa: E731
    return sorted(topics, key=last, reverse=True)


def topic_timeline(topic_key: str) -> dict[str, Any]:
    found = _topics([topic_key])
    if not found:
        raise EchoError("not_found", f"No topic {topic_key}.")
    return found[0]


# ---------------------------------------------------------------- stats and gaps
def stats() -> dict[str, Any]:
    row = db.fetch_one(
        """select (select count(*) from documents)::int as documents,
                  (select count(*) from items)::int as items,
                  (select count(*) from alerts where review_status = 'new')::int as new_alerts,
                  (select count(*) from links where review_state = 'pending')::int as pending_reviews,
                  (select coalesce(array_agg(distinct project order by project), '{}') from documents) as projects,
                  (select coalesce(array_agg(distinct source_type order by source_type), '{}') from documents) as source_types""")
    return {**row, "projects": list(row["projects"]), "source_types": list(row["source_types"])}


_SPACE = re.compile(r"\s+")
_KEY = re.compile(r"[^a-z0-9 ]")


def gap_key(question: str) -> str:
    return _SPACE.sub(" ", _KEY.sub(" ", question.lower())).strip()[:300]


def record_gap(question: str) -> None:
    """Count a question memory could not answer (shown on the knowledge-gaps tab)."""
    q = " ".join(question.split())[:500]
    if not q:
        return
    db.fetch_one(
        """insert into gaps (question_key, question) values (%s, %s)
           on conflict (question_key) do update set count = gaps.count + 1, last_asked_at = now(),
                                                    question = excluded.question
           returning question_key""",
        (crypto.blind_index(gap_key(q), "gaps.question_key"), crypto.encrypt(q, "gaps.question")),
    )


def gaps() -> list[dict[str, Any]]:
    rows = db.fetch_all("select question, count, last_asked_at from gaps order by count desc, last_asked_at desc limit 50")
    return [{"question": crypto.decrypt(r["question"], "gaps.question"), "count": r["count"], "last_asked_at": records.ts_str(r["last_asked_at"])} for r in rows]
