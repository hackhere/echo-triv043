"""Encryption at rest, done by the app (on top of Supabase's AES-256 disk encryption).

What is encrypted before it reaches the database (AES-256-GCM, a fresh 96-bit nonce per value,
the column name bound in as associated data so a value cannot be moved to another column):
  - documents.source_text: the full original text of every document;
  - query_runs.question, standalone_question and claims: what people asked and were answered;
  - gaps.question: unanswered questions. Their lookup key (gaps.question_key) is a keyed hash
    (HMAC-SHA256, a "blind index"), so equal questions still count together without storing
    the question in readable form.
What stays readable inside the database: the search index (chunks, items, alerts), because
Postgres full-text and fuzzy search must read those words. They are protected by TLS in transit,
Supabase's disk encryption at rest and database access control.

The key is ECHO_ENCRYPTION_KEY: 32 random bytes, base64url, kept only in backend/.env or the
Render environment (scripts/make_encryption_key.py creates it). Stored values look like
"enc:v1:<base64url(nonce + ciphertext + tag)>". Values without that prefix are older plaintext
rows and are returned as they are, so turning encryption on never breaks existing data;
scripts/encrypt_existing.py encrypts them in place.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
from functools import lru_cache

from core.config import get_settings

PREFIX = "enc:v1:"
NONCE_BYTES = 12


class CryptoError(RuntimeError):
    pass


def parse_key(value: str) -> bytes:
    """ECHO_ENCRYPTION_KEY → 32 bytes. Raises CryptoError (never showing the value) if malformed."""
    try:
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except (ValueError, TypeError) as exc:
        raise CryptoError("ECHO_ENCRYPTION_KEY is not valid base64.") from exc
    if len(raw) != 32:
        raise CryptoError(f"ECHO_ENCRYPTION_KEY must be 32 bytes; it is {len(raw)}.")
    return raw


def new_key() -> str:
    return base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip("=")


@lru_cache(maxsize=1)
def _keys() -> tuple[object, bytes] | None:
    value = get_settings().encryption_key
    if not value:
        return None
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    key = parse_key(value)
    index_key = hmac.new(key, b"echo-blind-index-v1", hashlib.sha256).digest()   # separate key for hashing
    return AESGCM(key), index_key


def enabled() -> bool:
    return _keys() is not None


def is_encrypted(value: object) -> bool:
    return isinstance(value, str) and value.startswith(PREFIX)


def encrypt(text: str | None, field: str) -> str | None:
    """Encrypt one value for one column. With no key set, the value is stored as it is."""
    keys = _keys()
    if text is None or keys is None or is_encrypted(text):
        return text
    nonce = os.urandom(NONCE_BYTES)
    sealed = keys[0].encrypt(nonce, text.encode("utf-8"), field.encode())
    return PREFIX + base64.urlsafe_b64encode(nonce + sealed).decode().rstrip("=")


def decrypt(value: str | None, field: str) -> str | None:
    """Plaintext of a stored value. Older unencrypted values pass through unchanged."""
    if not is_encrypted(value):
        return value
    keys = _keys()
    if keys is None:
        raise CryptoError("This data is encrypted but ECHO_ENCRYPTION_KEY is not set.")
    from cryptography.exceptions import InvalidTag
    body = value[len(PREFIX):]
    raw = base64.urlsafe_b64decode(body + "=" * (-len(body) % 4))
    try:
        return keys[0].decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], field.encode()).decode("utf-8")
    except InvalidTag as exc:
        raise CryptoError(f"Could not decrypt {field}: wrong key or the value was changed.") from exc


def blind_index(text: str, field: str) -> str:
    """A keyed hash for looking a value up by equality without storing it readably."""
    keys = _keys()
    if keys is None:
        return text
    return "h:" + hmac.new(keys[1], f"{field}\x00{text}".encode("utf-8"), hashlib.sha256).hexdigest()


def status() -> dict[str, object]:
    return {"at_rest": "aes-256-gcm" if enabled() else "off"}
