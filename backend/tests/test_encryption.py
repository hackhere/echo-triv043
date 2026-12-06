"""Encryption at rest (core/crypto.py) and in transit (TLS to the database, HTTPS headers)."""
import pytest

from core import config, crypto, db


@pytest.fixture
def key_on(monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: config.Settings(encryption_key=crypto.new_key()))
    monkeypatch.setattr(crypto, "get_settings", config.get_settings)
    crypto._keys.cache_clear()
    yield
    crypto._keys.cache_clear()


def test_round_trip_and_fresh_nonce(key_on):
    a = crypto.encrypt("Neha decided to use MailBox.", "documents.source_text")
    b = crypto.encrypt("Neha decided to use MailBox.", "documents.source_text")
    assert a.startswith("enc:v1:") and a != b and "MailBox" not in a
    assert crypto.decrypt(a, "documents.source_text") == "Neha decided to use MailBox."


def test_value_cannot_move_to_another_column_or_be_changed(key_on):
    a = crypto.encrypt("secret", "gaps.question")
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt(a, "query_runs.question")
    tampered = a[:-2] + ("A" if a[-2] != "A" else "B") + a[-1]
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt(tampered, "gaps.question")


def test_old_plaintext_still_reads_and_blind_index_is_stable(key_on):
    assert crypto.decrypt("written before encryption", "documents.source_text") == "written before encryption"
    k1 = crypto.blind_index("why spam", "gaps.question_key")
    assert k1 == crypto.blind_index("why spam", "gaps.question_key") and "spam" not in k1
    assert k1 != crypto.blind_index("why spam?", "gaps.question_key")


def test_no_key_means_plaintext_and_encrypted_data_needs_the_key(monkeypatch):
    crypto._keys.cache_clear()
    assert crypto.encrypt("x", "f") == "x" and not crypto.enabled()
    with pytest.raises(crypto.CryptoError):
        crypto.decrypt("enc:v1:AAAA", "f")


def test_bad_key_is_rejected_without_showing_it():
    with pytest.raises(crypto.CryptoError) as err:
        crypto.parse_key("dG9vLXNob3J0")
    assert "dG9v" not in str(err.value)


def test_remote_database_requires_tls(monkeypatch):
    monkeypatch.delenv("DATABASE_SSLROOTCERT", raising=False)
    assert db.tls_options("postgresql://u:p@aws-0-ap-southeast-1.pooler.supabase.com:5432/postgres") == {"sslmode": "require"}
    monkeypatch.setenv("DATABASE_SSLROOTCERT", "prod-ca.crt")
    assert db.tls_options("postgresql://u:p@db.example.com/x") == {"sslmode": "verify-full", "sslrootcert": "prod-ca.crt"}
    assert db.tls_options("postgresql://u:p@localhost/x") == {}


def test_qdrant_must_use_https(monkeypatch):
    with pytest.raises(config.SettingsError):
        config._check_transport("http://abc.cloud.qdrant.io:6333")
    config._check_transport("https://abc.cloud.qdrant.io:6333")
    config._check_transport("http://localhost:6333")


def test_https_redirect_and_security_headers(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import create_app
    monkeypatch.setattr(db, "ping", lambda *a, **k: True)
    client = TestClient(create_app(config.get_settings(), connect_db=False))
    r = client.get("/api/health", headers={"x-forwarded-proto": "http", "host": "echo.onrender.com"},
                   follow_redirects=False)
    assert r.status_code == 308 and r.headers["location"].startswith("https://")
    r = client.get("/api/health", headers={"x-forwarded-proto": "https", "host": "echo.onrender.com"})
    assert r.headers["strict-transport-security"].startswith("max-age=")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in client.get("/api/health").headers   # local http: no HSTS
