"""B1 · Settings, read once from environment variables.

Locally they come from backend/.env; on Render, from the service's environment variables
(real environment variables win over .env). Nothing secret is hard-coded, and error messages
name a missing variable but never print a value.
Limits match docs/API-CONTRACT.md section 1.

Status: built.
"""
from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass, field
from functools import lru_cache

from core import parse

VERSION = "0.1.0"
ENV_FILE = pathlib.Path(__file__).resolve().parents[1] / ".env"
REQUIRED = ("ADAPTION_API_KEY", "ADAPTION_MODEL", "DATABASE_URL", "WRITER_PASSCODE")
DEFAULT_CORS = "http://localhost:5500,http://127.0.0.1:5500"
LLM_TASKS = ("extract", "rewrite", "answer", "verify", "check")   # ADAPTION_MODEL_<TASK> overrides
DEFAULT_BUDGET_CREDITS = 25.0


@dataclass(frozen=True)
class Settings:
    adaption_api_key: str = ""           # ADAPTION_API_KEY, made in the team's Adaption account
    adaption_model: str = ""             # ADAPTION_MODEL, e.g. "stack/glm-5-3-flash-1" or "qwen3.5-397b"
    task_models: dict[str, str] = field(default_factory=dict)   # e.g. {"verify": "stack/echo-smart"}
    budget_credits: float = DEFAULT_BUDGET_CREDITS               # ADAPTION_BUDGET_CREDITS: stop calling past this
    database_url: str = ""               # DATABASE_URL, Supabase session pooler URI
    writer_passcode: str = ""            # WRITER_PASSCODE
    team_invite_key: str = ""            # TEAM_INVITE_KEY, optional: "" = derived from the passcode, "off" = no invite links
    qdrant_url: str = ""                 # QDRANT_URL: a Qdrant Cloud cluster URL; "" = Qdrant runs inside the app (backend/.qdrant); "off" = no vector search
    qdrant_api_key: str = ""             # QDRANT_API_KEY, for Qdrant Cloud
    encryption_key: str = ""             # ECHO_ENCRYPTION_KEY: 32 random bytes, base64url; "" = no app-level encryption
    db_ssl_root_cert: str = ""           # DATABASE_SSLROOTCERT: Supabase CA file; set = verify the server's certificate
    cors_origins: tuple[str, ...] = ()   # CORS_ORIGINS, comma-separated
    version: str = VERSION
    max_upload_bytes: int = parse.MAX_UPLOAD_BYTES
    max_text_chars: int = parse.MAX_TEXT_CHARS
    max_question_chars: int = 500
    max_history_turns: int = 6
    max_check_chars: int = 5_000
    llm_timeout_s: float = 60.0
    ask_rate_per_minute: int = 20
    auth_rate_per_minute: int = 10

    def __repr__(self) -> str:  # never show secrets in logs or tracebacks
        return f"Settings(model={self.adaption_model!r}, cors={self.cors_origins!r}, version={self.version!r})"


class SettingsError(RuntimeError):
    pass


def _encryption_key() -> str:
    value = os.environ.get("ECHO_ENCRYPTION_KEY", "").strip()
    if value:
        from core.crypto import CryptoError, parse_key
        try:
            parse_key(value)
        except CryptoError as exc:
            raise SettingsError(str(exc) + " Run: python scripts/make_encryption_key.py") from exc
    return value


def _check_transport(qdrant_url: str) -> None:
    """Everything leaving the server must be encrypted: a remote Qdrant must use https."""
    if qdrant_url and qdrant_url.lower() != "off" and qdrant_url.lower().startswith("http://"):
        host = qdrant_url[7:].split("/")[0].split(":")[0]
        if host not in ("localhost", "127.0.0.1"):
            raise SettingsError("QDRANT_URL must start with https:// so vectors travel encrypted.")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Load and validate settings once. Fail fast, naming any missing variable (never its value)."""
    try:
        from dotenv import load_dotenv
        load_dotenv(ENV_FILE, override=False)
    except ImportError:  # python-dotenv is in requirements; on Render the variables are already set
        pass
    missing = [name for name in REQUIRED if not os.environ.get(name, "").strip()]
    if missing:
        raise SettingsError(
            "Missing settings: " + ", ".join(missing)
            + ". Fill them in backend/.env (local) or in the Render environment variables."
        )
    _check_transport(os.environ.get("QDRANT_URL", "").strip())
    origins = os.environ.get("CORS_ORIGINS", "").strip() or DEFAULT_CORS
    task_models = {t: os.environ[f"ADAPTION_MODEL_{t.upper()}"].strip() for t in LLM_TASKS
                   if os.environ.get(f"ADAPTION_MODEL_{t.upper()}", "").strip()}
    try:
        budget = float(os.environ.get("ADAPTION_BUDGET_CREDITS", "").strip() or DEFAULT_BUDGET_CREDITS)
    except ValueError as exc:
        raise SettingsError("ADAPTION_BUDGET_CREDITS must be a number, e.g. 25") from exc
    return Settings(
        adaption_api_key=os.environ["ADAPTION_API_KEY"].strip(),
        adaption_model=os.environ["ADAPTION_MODEL"].strip(),
        task_models=task_models,
        budget_credits=budget,
        database_url=os.environ["DATABASE_URL"].strip(),
        writer_passcode=os.environ["WRITER_PASSCODE"].strip(),
        team_invite_key=os.environ.get("TEAM_INVITE_KEY", "").strip(),
        qdrant_url=os.environ.get("QDRANT_URL", "").strip().rstrip("/"),
        qdrant_api_key=os.environ.get("QDRANT_API_KEY", "").strip(),
        encryption_key=_encryption_key(),
        db_ssl_root_cert=os.environ.get("DATABASE_SSLROOTCERT", "").strip(),
        cors_origins=tuple(o.strip().rstrip("/") for o in origins.split(",") if o.strip()),
    )
