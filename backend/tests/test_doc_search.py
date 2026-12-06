"""Library search: word picking, snippets, ranking and the endpoint shape (database calls are stubbed)."""
from fastapi.testclient import TestClient

from app.main import create_app
from core import documents, search
from core.config import get_settings


def _doc(i, title, summary=""):
    return {"id": i, "title": title, "source_type": "report", "project": "Atlas", "source_date": "2026-05-06",
            "ingested_at": "2026-12-05T00:00:00Z", "status": "ready", "discovery_status": "done",
            "summary": summary, "item_count": 1, "alert_count": 0}


def test_query_terms_drop_little_words():
    assert documents.query_terms("Why did we choose PostgreSQL for the event store?") == ["choose", "postgresql", "event", "store"]


def test_snippet_starts_near_the_first_match():
    text = "x " * 200 + "the launch moved to 30 September because of review time " + "y " * 200
    s = documents.snippet(text, ["september"])
    assert "September" in s and s.startswith("…") and s.endswith("…") and len(s) <= 260


def test_title_match_first_then_text_then_facts(monkeypatch):
    docs = [_doc("D05", "Atlas roadmap meeting"), _doc("D06", "Re: launch date moved"), _doc("D09", "Timezone lessons")]
    monkeypatch.setattr(documents, "list_documents", lambda *a: docs)
    monkeypatch.setattr(search, "search_chunks", lambda q, k: [{"document_id": "D06", "text": "Atlas launch moved."}])
    monkeypatch.setattr(search, "search_items", lambda q, k: [
        {"document_id": "D09", "type": "lesson", "title": "Store UTC", "statement": "Atlas reports use UTC."},
        {"document_id": "D01", "type": "issue", "title": "Pool exhausted", "statement": "Unrelated."}])
    out = documents.search_documents("atlas")
    assert [(r["document"]["id"], r["match"]) for r in out] == [("D05", "title"), ("D06", "text"), ("D09", "facts")]
    assert out[2]["facts"] == [{"type": "lesson", "title": "Store UTC"}]


def test_near_misses_without_the_words_are_left_out(monkeypatch):
    monkeypatch.setattr(documents, "list_documents", lambda *a: [_doc("D02", "Postmortem"), _doc("D09", "Timezone lessons")])
    monkeypatch.setattr(search, "search_chunks", lambda q, k: [{"document_id": "D02", "text": "Pool size raised."},
                                                              {"document_id": "D09", "text": "Store timezones in UTC."}])
    monkeypatch.setattr(search, "search_items", lambda q, k: [])
    assert [r["document"]["id"] for r in documents.search_documents("timezones")] == ["D09"]
    assert documents.search_documents("parental leave") == []
    assert documents.search_documents("   ") == []


def test_search_endpoint_shape(monkeypatch):
    monkeypatch.setattr(documents, "search_documents", lambda q: [{"document": _doc("D05", "Atlas roadmap"), "match": "title", "snippet": "", "facts": []}])
    c = TestClient(create_app(get_settings(), connect_db=False))
    r = c.get("/api/documents/search", params={"q": "atlas"})
    assert r.status_code == 200 and r.json()["results"][0]["document"]["id"] == "D05"
    assert c.get("/api/documents/search").status_code == 400


def test_vector_ranking_joins_the_fusion(monkeypatch):
    """Qdrant's ids go into the same SQL as an ordered array; with Qdrant off the array is empty."""
    from core import search, vectors
    seen = {}
    monkeypatch.setattr(search.db, "fetch_all", lambda sql, p: seen.update(p) or [])
    search.search_chunks("emails going to spam")
    assert seen["vec"] == []
    monkeypatch.setattr(vectors, "enabled", lambda: True)
    monkeypatch.setattr(vectors, "ready", lambda: True)
    monkeypatch.setattr(vectors, "embed_query", lambda t: [0.1] * vectors.DIM)
    monkeypatch.setattr(vectors, "nearest", lambda name, v, k, ex=None: ["ch_a", "ch_b"])
    search.search_chunks("emails going to spam")
    assert seen["vec"] == ["ch_a", "ch_b"]


def test_vector_point_ids_are_stable_uuids():
    from core import vectors
    import uuid
    a = vectors.point_id("ch_doc_1_1")
    assert a == vectors.point_id("ch_doc_1_1") and uuid.UUID(a)
    assert a != vectors.point_id("ch_doc_1_2")
