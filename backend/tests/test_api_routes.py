"""B9 · Every contract endpoint is mounted, writer endpoints need the passcode, and responses
are checked against the contract schemas. The core functions are faked: no database, no model."""
import copy
import json
import pathlib

import pytest
from fastapi.testclient import TestClient

from app import deps
from app.main import create_app
from core import answer, discover, documents, ingest, memory
from core.config import get_settings

EXAMPLES = pathlib.Path(__file__).resolve().parents[2] / "contract" / "examples"
WRITER = {"X-Writer-Passcode": "test-passcode"}


def example(name):
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


@pytest.fixture()
def client():
    for limiter in (deps.ask_limiter, deps.auth_limiter, deps.upload_limiter, deps.check_limiter):
        limiter.reset()
    return TestClient(create_app(get_settings(), connect_db=False), raise_server_exceptions=False)


CONTRACT_ROUTES = {
    ("GET", "/api/health"), ("POST", "/api/auth/check"), ("GET", "/api/stats"), ("GET", "/api/documents"),
    ("GET", "/api/documents/{document_id}"), ("POST", "/api/documents"), ("DELETE", "/api/documents/{document_id}"),
    ("POST", "/api/documents/{document_id}/discover"), ("POST", "/api/ask"), ("GET", "/api/alerts"),
    ("PATCH", "/api/alerts/{alert_id}"), ("POST", "/api/echo-check"), ("GET", "/api/topics"),
    ("GET", "/api/topics/{topic_key}"), ("GET", "/api/reviews"), ("POST", "/api/reviews/{link_id}"), ("GET", "/api/gaps"),
}


def test_all_17_contract_endpoints_are_mounted(client):
    paths = client.app.openapi()["paths"]       # what /docs shows
    routes = {(m.upper(), path) for path, ops in paths.items() for m in ops}
    assert CONTRACT_ROUTES <= routes
    assert len(CONTRACT_ROUTES) == 17


@pytest.mark.parametrize("method, path", [
    ("POST", "/api/documents"), ("DELETE", "/api/documents/D04"), ("POST", "/api/documents/D04/discover"),
    ("PATCH", "/api/alerts/al_1"), ("POST", "/api/echo-check"), ("POST", "/api/reviews/lk_1"),
    ("POST", "/api/connectors/import"), ("POST", "/api/connectors/imap/sync"),
])
def test_writer_endpoints_need_the_passcode(client, method, path):
    r = client.request(method, path, json={})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_contract_examples_pass_the_response_schemas(client, monkeypatch):
    """The mock data the UI was built on must validate against the live response models."""
    monkeypatch.setattr(documents, "list_documents", lambda *a: example("documents.list.json")["documents"])
    monkeypatch.setattr(documents, "get_document", lambda i: example("document.D04.json"))
    monkeypatch.setattr(discover, "list_alerts", lambda *a: example("alerts.list.json")["alerts"])
    monkeypatch.setattr(memory, "stats", lambda: example("stats.json"))
    monkeypatch.setattr(memory, "list_reviews", lambda s: example("reviews.pending.json")["reviews"])
    monkeypatch.setattr(memory, "topic_timeline", lambda k: example("topic.atlas-launch-date.json"))
    monkeypatch.setattr(memory, "gaps", lambda: example("gaps.json")["gaps"])
    monkeypatch.setattr(answer, "answer_question", lambda q, h: example("ask.answered.json"))
    monkeypatch.setattr(discover, "echo_check", lambda *a: example("echo-check.C2.json")["matches"])
    for path in ("/api/documents", "/api/documents/D04", "/api/alerts", "/api/stats", "/api/reviews",
                 "/api/topics/atlas-launch-date", "/api/gaps"):
        r = client.get(path)
        assert r.status_code == 200, (path, r.text[:300])
    assert client.post("/api/ask", json={"question": "Why PostgreSQL?", "history": []}).status_code == 200
    r = client.post("/api/echo-check", json={"text": "Use MongoDB for the analytics sandbox."}, headers=WRITER)
    assert r.status_code == 200 and r.json()["matches"][0]["id"] is None


def test_a_response_that_breaks_the_contract_fails_loudly(client, monkeypatch):
    bad = copy.deepcopy(example("document.D04.json"))
    bad["items"][0]["memory_state"] = "maybe"
    monkeypatch.setattr(documents, "get_document", lambda i: bad)
    r = client.get("/api/documents/D04")
    assert r.status_code == 500 and r.json()["error"]["code"] == "internal"


def test_upload_passes_form_fields_and_file(client, monkeypatch):
    seen = {}

    def fake_ingest(**kw):
        seen.update(kw)
        return example("upload.L1.json")

    monkeypatch.setattr(ingest, "ingest_document", fake_ingest)
    r = client.post("/api/documents", headers=WRITER,
                    data={"title": "COMET-212", "source_type": "ticket", "project": "Comet", "source_date": "2026-12-05"},
                    files={"file": ("L1.txt", b"Nightly export jobs time out.", "text/plain")})
    assert r.status_code == 201, r.text[:300]
    assert seen["filename"] == "L1.txt" and seen["data"] == b"Nightly export jobs time out." and seen["text"] is None
    r = client.post("/api/documents", headers=WRITER,
                    data={"title": "Pasted", "source_type": "note", "project": "Comet", "text": "Some pasted text."})
    assert r.status_code == 201 and seen["data"] is None and seen["text"] == "Some pasted text."


def test_bad_input_uses_the_error_shape(client):
    r = client.post("/api/reviews/lk_1", headers=WRITER, json={"action": "approve", "reason": "x", "reviewer": "y"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    r = client.patch("/api/alerts/al_1", headers=WRITER, json={"review_status": "new"})
    assert r.status_code == 400


def test_the_website_is_served_with_the_api_at_its_own_address(client):
    r = client.get("/")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    page = r.text
    assert "window.ECHO_API = location.origin;" in page
    assert page.index("window.ECHO_API") < page.index('src="js/app.js"'), "set before the app script runs"
    assert client.get("/js/app.js").status_code == 200 and client.get("/css/echo.css").status_code == 200
