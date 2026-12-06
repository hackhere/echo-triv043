"""B5 · Hybrid search: Postgres word and fuzzy rankings plus a Qdrant meaning ranking.

Ranked lists, merged by reciprocal rank fusion (RRF, k = 60):
  - meaning (vectors): the nearest chunks or items in Qdrant (core/vectors.py), found by an
    embedding of the question, so different wording with the same meaning still matches.
    Qdrant returns ids in order; they go into the same SQL statement as an ordered array, so
    the search is still one database round trip. Without Qdrant the list is simply empty;
  - full-text search over chunks: the question's words OR-ed together (plainto_tsquery with
    & turned into |, so a question does not need every word to match), ranked with ts_rank_cd.
    Each chunk is searched together with its document's title and project (chunks.context), so
    the "Fix" section of a post-mortem is found by "How was the Beacon checkout outage fixed?"
    although the section itself never says Beacon or checkout;
  - trigram word similarity (pg_trgm) over the same chunk text with its context, for near-miss
    wording and identifiers;
  - full-text search over extracted items (title, statement, scope, rationale, keywords), mapped
    to the chunk each item's quote sits in. Items are short model-written summaries with search
    keywords, so they catch questions phrased differently from the source.
Results are spread across documents (at most 2 chunks per document in the first pass) so one
long document cannot crowd out the rest. All lists and the rows they rank come back in one
database round trip (~200 ms to the Tokyo database).

Status: built.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from core import db, vectors
from core.records import ITEM_SELECT

RRF_K = 60
LIST_DEPTH = 30
TRIGRAM_MIN = 0.25
PER_DOCUMENT = 2
MAX_QUERY_CHARS = 5_000

_OR_QUERY = "replace(plainto_tsquery('english', %(q)s)::text, '&', '|')::tsquery"

CHUNK_LISTS = f"""
with q as (select {_OR_QUERY} as query),
vec as (select v.id, v.r from unnest(%(vec)s::text[]) with ordinality as v(id, r)),
fts as (
  select c.id, row_number() over (order by ts_rank_cd(c.tsv, q.query, 32) desc, c.id) as r
    from chunks c, q where c.tsv @@ q.query),
tri as (
  select c.id, row_number() over (order by s desc, c.id) as r
    from (select c.id, word_similarity(%(q)s, c.search_text) as s from chunks c) c where s >= %(tmin)s),
itm as (
  select i.chunk_id as id, row_number() over (order by max(ts_rank_cd(i.tsv, q.query, 32)) desc, i.chunk_id) as r
    from items i, q where i.tsv @@ q.query and i.chunk_id is not null group by i.chunk_id)
select 'fts' as list, id, r from fts where r <= %(depth)s
union all select 'tri', id, r from tri where r <= %(depth)s
union all select 'itm', id, r from itm where r <= %(depth)s
union all select 'vec', id, r from vec where r <= %(depth)s
"""

ITEM_LISTS = f"""
with q as (select {_OR_QUERY} as query),
vec as (select v.id, v.r from unnest(%(vec)s::text[]) with ordinality as v(id, r)),
fts as (
  select i.id, row_number() over (order by ts_rank_cd(i.tsv, q.query, 32) desc, i.id) as r
    from items i, q where i.tsv @@ q.query and i.document_id is distinct from %(exclude)s),
tri as (
  select i.id, row_number() over (order by s desc, i.id) as r
    from (select i.id, word_similarity(i.search_text, %(q)s) as s from items i
           where i.document_id is distinct from %(exclude)s) i where s >= %(tmin)s)
select 'fts' as list, id, r from fts where r <= %(depth)s
union all select 'tri', id, r from tri where r <= %(depth)s
union all select 'vec', id, r from vec where r <= %(depth)s
"""



def rrf(lists: list[dict[str, Any]]) -> list[tuple[str, float]]:
    """Merge rows of (list, id, r) by reciprocal rank fusion. Best first; ties broken by id."""
    score: dict[str, float] = defaultdict(float)
    for row in lists:
        score[row["id"]] += 1.0 / (RRF_K + row["r"])
    return sorted(score.items(), key=lambda kv: (-kv[1], kv[0]))


def spread(ranked: list[dict[str, Any]], k: int, per_doc: int = PER_DOCUMENT) -> list[dict[str, Any]]:
    """Top k, taking at most `per_doc` hits from one document first, then filling up in rank order."""
    picked, count, rest = [], defaultdict(int), []
    for hit in ranked:
        if count[hit["document_id"]] < per_doc:
            picked.append(hit)
            count[hit["document_id"]] += 1
        else:
            rest.append(hit)
        if len(picked) == k:
            return picked
    return picked + rest[:k - len(picked)]


def _params(query: str, exclude: str | None = None, vec: list[str] | None = None) -> dict[str, Any]:
    return {"q": query[:MAX_QUERY_CHARS], "tmin": TRIGRAM_MIN, "depth": LIST_DEPTH, "exclude": exclude,
            "vec": vec or []}


def _nearest(collection: str, text: str, *, question: bool, exclude: str | None = None) -> list[str]:
    """Qdrant's ranking for this text, or [] when vector search is off, not ready or failing."""
    if not vectors.enabled() or not vectors.ready():
        return []
    try:
        text = text[:MAX_QUERY_CHARS]
        vector = vectors.embed_query(text) if question else vectors.embed_passages([text])[0]
    except Exception:
        return []
    return vectors.nearest(collection, vector, LIST_DEPTH, exclude)


# The ranked lists and the rows they point at come back together: one round trip per search.
CHUNK_HITS = f"""
with hits as ({CHUNK_LISTS})
select h.list, h.r, h.id, c.id as chunk_id, c.document_id, d.title as document_title, d.source_type, d.project,
       d.source_date, c.text, c.start_offset, c.end_offset, c.locator
  from hits h join chunks c on c.id = h.id join documents d on d.id = c.document_id
 where d.status = 'ready'
"""

ITEM_HITS = f"""
with hits as ({ITEM_LISTS})
select h.list, h.r, s.* from hits h join ({ITEM_SELECT}) s on s.id = h.id
"""

_RANK_KEYS = ("list", "r")


def _ranked_rows(rows: list[dict[str, Any]], drop: tuple[str, ...]) -> list[dict[str, Any]]:
    """RRF over (list, id, r) rows; each id once, best first, with its score and without rank columns."""
    by_id = {r["id"]: r for r in rows}
    return [{**{k: v for k, v in by_id[i].items() if k not in drop}, "score": round(s, 5)} for i, s in rrf(rows)]


def search_chunks(query: str, *, k: int = 8) -> list[dict[str, Any]]:
    """Chunks for answering a question, best first, each with its document's metadata and score."""
    if not query.strip():
        return []
    vec = _nearest(vectors.CHUNKS, query, question=True)
    return spread(_ranked_rows(db.fetch_all(CHUNK_HITS, _params(query, vec=vec)), (*_RANK_KEYS, "id")), k)


def search_items(text: str, *, k: int = 8, exclude_document_id: str | None = None) -> list[dict[str, Any]]:
    """Past items similar to new text (Echo discovery candidates): item rows plus a score."""
    if not text.strip():
        return []
    vec = _nearest(vectors.ITEMS, text, question=False, exclude=exclude_document_id)
    hits = _ranked_rows(db.fetch_all(ITEM_HITS, _params(text, exclude_document_id, vec)), _RANK_KEYS)[: k * 3]
    return spread(hits, k, per_doc=3)
