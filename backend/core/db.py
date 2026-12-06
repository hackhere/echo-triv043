"""B1 · Postgres access (Supabase): one small psycopg connection pool, and all SQL setup in one place.

Tables live in the "echo" schema (db/schema.sql). Every connection gets
search_path = echo, public, extensions, so queries can say `documents` instead of `echo.documents`.
Rows come back as dicts. Prepared statements are off, so the same code also works through
Supabase's transaction pooler (port 6543) if we ever switch to it.

Connections are in autocommit mode, so fetch_one / fetch_all send one statement in one round trip
(it is its own transaction). Work that must be atomic uses transaction(), which adds BEGIN and
COMMIT. Each round trip to the Tokyo database costs about 260 ms, so this matters: a single read
used to be BEGIN + query + COMMIT, about 930 ms.

Status: built.
"""
from __future__ import annotations

import logging
import os
import pathlib
import secrets
from contextlib import contextmanager
from typing import Any, Iterator

import psycopg
import psycopg.conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

log = logging.getLogger("echo.db")
SCHEMA_FILE = pathlib.Path(__file__).resolve().parents[1] / "db" / "schema.sql"
SEARCH_PATH = "echo, public, extensions"
TABLES = ("documents", "chunks", "items", "links", "alerts", "query_runs", "gaps", "llm_calls")

_pool: ConnectionPool | None = None
_LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1", "")


def tls_options(database_url: str) -> dict[str, str]:
    """Encryption in transit to the database. A remote database must use TLS ("require"); with
    DATABASE_SSLROOTCERT (Supabase's CA certificate file) the server's identity is verified too
    ("verify-full"), which also stops a man-in-the-middle. A database on this machine is exempt."""
    try:
        host = psycopg.conninfo.conninfo_to_dict(database_url).get("host") or ""
    except psycopg.ProgrammingError:
        host = ""
    if host in _LOCAL_HOSTS:
        return {}
    cert = os.environ.get("DATABASE_SSLROOTCERT", "").strip()
    return {"sslmode": "verify-full", "sslrootcert": cert} if cert else {"sslmode": "require"}


def new_id(prefix: str) -> str:
    """Opaque id such as it_3f9a1c2b7d4e (contract: items it_, links lk_, alerts al_, runs run_)."""
    return f"{prefix}_{secrets.token_hex(6)}"


def _configure(conn: psycopg.Connection) -> None:
    conn.execute(f"set search_path = {SEARCH_PATH}")
    conn.commit()


def init_pool(database_url: str, *, min_size: int = 1, max_size: int = 4) -> None:
    """Open the pool at app start-up. Connections are made in the background, so a database
    that is down does not stop the app from starting; /api/health then reports db: down."""
    global _pool
    if _pool is not None:
        return
    _pool = ConnectionPool(
        database_url,
        min_size=min_size,
        max_size=max_size,
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 10, "autocommit": True,
                **tls_options(database_url)},
        configure=_configure,
        timeout=15,
        name="echo",
        open=True,
    )


def pool_open() -> bool:
    return _pool is not None


def close_pool() -> None:
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def _require_pool() -> ConnectionPool:
    if _pool is None:
        raise RuntimeError("Database pool is not open; call init_pool() first.")
    return _pool


@contextmanager
def transaction() -> Iterator[psycopg.Cursor[dict[str, Any]]]:
    """Yield a cursor inside one transaction; commit on success, roll back on error."""
    with _require_pool().connection() as conn:
        with conn.transaction():
            with conn.cursor() as cur:
                yield cur


@contextmanager
def _single_statement() -> Iterator[psycopg.Cursor[dict[str, Any]]]:
    """A cursor for exactly one statement: autocommit makes it atomic without BEGIN/COMMIT."""
    with _require_pool().connection() as conn:
        with conn.cursor() as cur:
            yield cur


def fetch_all(sql: str, params: Any = None) -> list[dict[str, Any]]:
    """Run one statement (a select, or a write with RETURNING) and return all rows."""
    with _single_statement() as cur:
        cur.execute(sql, params)
        return list(cur.fetchall())


def fetch_one(sql: str, params: Any = None) -> dict[str, Any] | None:
    """Run one statement (a select, or a write with RETURNING) and return the first row."""
    with _single_statement() as cur:
        cur.execute(sql, params)
        return cur.fetchone()


def execute(sql: str, params: Any = None) -> int:
    """Run one write statement without RETURNING; return the number of rows it touched."""
    with _single_statement() as cur:
        cur.execute(sql, params)
        return cur.rowcount


def tls_in_use() -> bool | None:
    """Whether the pool's connection to the database is encrypted (None if unknown)."""
    if _pool is None:
        return None
    try:
        with _pool.connection(timeout=3) as conn:
            return bool(conn.pgconn.ssl_in_use)
    except Exception:
        return None


def ping(timeout_s: float = 3.0) -> bool:
    """True when a trivial query succeeds within the timeout. Used by /api/health."""
    if _pool is None:
        return False
    try:
        with _pool.connection(timeout=timeout_s) as conn:
            conn.execute("select 1")
        return True
    except Exception as exc:  # health must never raise
        log.warning("database ping failed: %s", type(exc).__name__)
        return False


def apply_schema(database_url: str) -> None:
    """Create or update every Echo table (idempotent). Uses its own short-lived connection."""
    sql = SCHEMA_FILE.read_text(encoding="utf-8")
    with psycopg.connect(database_url, autocommit=True, prepare_threshold=None, connect_timeout=10,
                         **tls_options(database_url)) as conn:
        conn.execute(sql)


def reset_schema(database_url: str) -> None:
    """Drop all Echo data and recreate the tables. Only for scripts (seed --reset), never an endpoint."""
    with psycopg.connect(database_url, autocommit=True, prepare_threshold=None, connect_timeout=10,
                         **tls_options(database_url)) as conn:
        conn.execute("drop schema if exists echo cascade")
    apply_schema(database_url)


def table_counts(database_url: str) -> dict[str, int]:
    with psycopg.connect(database_url, prepare_threshold=None, connect_timeout=10, **tls_options(database_url)) as conn:
        return {t: conn.execute(f"select count(*) from echo.{t}").fetchone()[0] for t in TABLES}
