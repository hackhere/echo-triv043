"""B1 · Request guards used by the routers.

require_writer: checks the X-Writer-Passcode header (constant-time compare) for upload,
                delete, review and alert updates. The header may hold the writer passcode or the
                team invite key (see invite_key). Wrong or missing → 401.
RateLimiter:    per-client sliding window (e.g. 20 asks a minute) → 429 with retry_after_s.
                In memory, which is enough for one Render instance.

Status: built.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import threading
import time
from collections import defaultdict, deque

from fastapi import Header, Request

from app.errors import ApiError
from core.config import Settings, get_settings


def invite_key() -> str | None:
    """The key in team invite links: TEAM_INVITE_KEY when set, otherwise derived from the passcode, so it
    needs no setup and changing the passcode also cancels every link. TEAM_INVITE_KEY=off turns links off."""
    s = get_settings()
    if s.team_invite_key.lower() == "off" or not s.writer_passcode:
        return None
    if s.team_invite_key:
        return s.team_invite_key
    return hmac.new(s.writer_passcode.encode("utf-8"), b"echo-team-invite-v1", hashlib.sha256).hexdigest()[:24]


def _same(given: str, expected: str | None) -> bool:
    return bool(expected) and hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def passcode_ok(given: str | None) -> bool:
    """True for the writer passcode or the team invite key."""
    if not given:
        return False
    return _same(given, get_settings().writer_passcode) | _same(given, invite_key())


def require_writer(x_writer_passcode: str | None = Header(default=None)) -> None:
    if not passcode_ok(x_writer_passcode):
        raise ApiError("unauthorized", "Writer mode is needed for this action. Enter the writer passcode.")


def client_key(request: Request) -> str:
    """The caller's address. On Render the real client is the first X-Forwarded-For entry."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(self, name: str, per_minute: int, window_s: float = 60.0) -> None:
        self.name = name
        self.limit = per_minute
        self.window = window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                wait = max(1, math.ceil(self.window - (now - hits[0])))
                raise ApiError("rate_limited", f"Too many requests. Try again in {wait} seconds.", retry_after_s=wait)
            hits.append(now)

    def __call__(self, request: Request) -> None:  # usable as a FastAPI dependency
        self.check(client_key(request))

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


ask_limiter = RateLimiter("ask", per_minute=Settings.ask_rate_per_minute)
auth_limiter = RateLimiter("auth", per_minute=Settings.auth_rate_per_minute)
upload_limiter = RateLimiter("upload", per_minute=6)     # each upload is an extraction + discovery call
check_limiter = RateLimiter("check", per_minute=10)      # each Draft Check is one model call
search_limiter = RateLimiter("search", per_minute=90)    # Library search, typed live: database only, no model call
