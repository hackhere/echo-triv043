"""B1 · App shell: health, writer passcode, error shape, CORS, rate limits. No database needed."""
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient

from app import deps
from app.errors import ApiError
from app.main import create_app
from core import db
from core.config import get_settings


@pytest.fixture()
def client(monkeypatch):
    deps.auth_limiter.reset()
    app = create_app(get_settings(), connect_db=False)

    @app.get("/api/_boom")
    def boom():
        raise RuntimeError("secret detail that must not leak")

    @app.get("/api/_busy")
    def busy():
        raise ApiError("provider_busy", "The AI provider is busy.", retry_after_s=30)

    @app.post("/api/_write", dependencies=[Depends(deps.require_writer)])
    def write():
        return {"ok": True}

    return TestClient(app, raise_server_exceptions=False)


def test_settings_come_from_test_env_not_real_file():
    s = get_settings()
    assert s.writer_passcode == "test-passcode"
    assert "test-passcode" not in repr(s) and "test-key" not in repr(s)


def test_health_reports_db_state(client, monkeypatch):
    monkeypatch.setattr(db, "ping", lambda *a, **k: True)
    body = client.get("/api/health").json()
    assert {k: body[k] for k in ("status", "db", "version")} == {"status": "ok", "db": "ok", "version": "0.1.0"}
    assert body["vectors"] == {"mode": "off", "ready": False, "model": None}
    assert body["encryption"]["at_rest"] == "off"
    monkeypatch.setattr(db, "ping", lambda *a, **k: False)
    assert client.get("/api/health").json()["db"] == "down"


def test_auth_check(client):
    assert client.post("/api/auth/check", json={"passcode": "test-passcode"}).json() == {"ok": True}
    r = client.post("/api/auth/check", json={"passcode": "wrong"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "unauthorized"


def test_auth_check_is_rate_limited(client):
    for _ in range(10):
        client.post("/api/auth/check", json={"passcode": "wrong"})
    r = client.post("/api/auth/check", json={"passcode": "test-passcode"})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "rate_limited" and r.json()["error"]["retry_after_s"] >= 1
    assert r.headers["Retry-After"]


def test_writer_header_guard(client):
    assert client.post("/api/_write").status_code == 401
    assert client.post("/api/_write", headers={"X-Writer-Passcode": "nope"}).status_code == 401
    assert client.post("/api/_write", headers={"X-Writer-Passcode": "test-passcode"}).json() == {"ok": True}


def test_error_shapes(client):
    r = client.get("/api/nothing-here")
    assert r.status_code == 404 and r.json() == {"error": {"code": "not_found", "message": "Not found.", "retry_after_s": None}}
    r = client.get("/api/_busy")
    assert r.status_code == 503 and r.json()["error"]["retry_after_s"] == 30
    r = client.post("/api/auth/check", json={"passcode": 123})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"


def test_internal_errors_do_not_leak(client):
    r = client.get("/api/_boom")
    assert r.status_code == 500
    assert r.json()["error"]["code"] == "internal"
    assert "secret detail" not in r.text


def test_cors_allows_the_ui_origin_only(client):
    ok = client.options("/api/health", headers={"Origin": "http://127.0.0.1:5500", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:5500"
    bad = client.options("/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in bad.headers


def test_rate_limiter_window():
    lim = deps.RateLimiter("t", per_minute=2, window_s=60)
    lim.check("a")
    lim.check("a")
    with pytest.raises(ApiError) as err:
        lim.check("a")
    assert err.value.code == "rate_limited"
    lim.check("b")  # other clients are unaffected


# ---- team invite links
def test_invite_key_is_derived_stable_and_not_the_passcode():
    key = deps.invite_key()
    assert key and len(key) == 24 and key != "test-passcode" and key == deps.invite_key()


def test_invite_key_works_as_writer_credential(client):
    key = deps.invite_key()
    assert client.post("/api/auth/check", json={"passcode": key}).json() == {"ok": True}
    assert client.post("/api/_write", headers={"X-Writer-Passcode": key}).json() == {"ok": True}


def test_only_writers_can_get_the_invite_key(client):
    assert client.get("/api/auth/invite").status_code == 401
    r = client.get("/api/auth/invite", headers={"X-Writer-Passcode": "test-passcode"})
    assert r.json() == {"key": deps.invite_key()}


def test_custom_invite_key_cancels_derived_links_and_off_disables(client, monkeypatch):
    import dataclasses
    old = deps.invite_key()
    monkeypatch.setattr(deps, "get_settings", lambda: dataclasses.replace(get_settings(), team_invite_key="team-key-2"))
    assert client.post("/api/_write", headers={"X-Writer-Passcode": old}).status_code == 401
    assert client.post("/api/_write", headers={"X-Writer-Passcode": "team-key-2"}).status_code == 200
    monkeypatch.setattr(deps, "get_settings", lambda: dataclasses.replace(get_settings(), team_invite_key="off"))
    assert client.post("/api/_write", headers={"X-Writer-Passcode": "team-key-2"}).status_code == 401
    assert client.post("/api/_write", headers={"X-Writer-Passcode": "test-passcode"}).status_code == 200
    assert client.get("/api/auth/invite", headers={"X-Writer-Passcode": "test-passcode"}).status_code == 404
