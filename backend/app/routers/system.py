"""B1 (+B8 later) · System endpoints.

GET  /api/health      {"status": "ok", "db": "ok" | "down", "version": "0.1.0"}   (contract #1)
POST /api/auth/check  {"passcode": "..."} → {"ok": true} or 401 unauthorized     (contract #2)
                      The passcode may also be the team invite key from an invite link.
GET  /api/auth/invite ✍️ {"key": "..."}: the key for a team invite link (404 when links are off)
Stats, gaps and usage live in routers/memory.py.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app import schemas
from app.deps import auth_limiter, invite_key, passcode_ok, require_writer
from app.errors import ApiError
from core import crypto, db, vectors
from core.config import get_settings

router = APIRouter(tags=["system"])


class PasscodeIn(BaseModel):
    passcode: str = Field(default="", max_length=200)


@router.get("/health", response_model=schemas.Health)
def health() -> dict:
    return {"status": "ok", "db": "ok" if db.ping() else "down", "version": get_settings().version,
            "vectors": vectors.status(),
            "encryption": {**crypto.status(), "db_tls": db.tls_in_use()}}


@router.post("/auth/check", dependencies=[Depends(auth_limiter)])
def auth_check(body: PasscodeIn) -> dict:
    if not passcode_ok(body.passcode):
        raise ApiError("unauthorized", "That passcode is not correct.")
    return {"ok": True}


@router.get("/auth/invite", dependencies=[Depends(require_writer)])
def auth_invite() -> dict:
    """For a writer: the key that goes into a team invite link (/#join=<key>)."""
    key = invite_key()
    if key is None:
        raise ApiError("not_found", "Team invite links are turned off on this server (TEAM_INVITE_KEY=off).")
    return {"key": key}
