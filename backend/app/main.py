"""B1 · FastAPI application.

Creates the app, loads settings, opens the database pool, makes sure the tables exist,
sets CORS to CORS_ORIGINS, installs the error handlers (app/errors.py) and mounts every
router under /api.

Run locally (from backend/):   uvicorn app.main:app --reload --port 8000
Render start command:          uvicorn app.main:app --host 0.0.0.0 --port $PORT   (root directory: backend/)

Status: built.
"""
from __future__ import annotations

import logging
import os
import pathlib
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app import errors
from app.routers import connectors, documents, echo, memory, system
from core import db, vectors
from core.config import Settings, get_settings

log = logging.getLogger("echo")


def create_app(settings: Settings | None = None, *, connect_db: bool = True) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if connect_db:
            try:
                db.apply_schema(settings.database_url)
            except Exception as exc:  # start anyway; /api/health shows db: down
                log.error("could not apply the database schema: %s", type(exc).__name__)
            db.init_pool(settings.database_url, max_size=6)
            vectors.start_background_sync()   # Qdrant: create collections, load the model, index what is missing
        yield
        if connect_db:
            db.close_pool()

    app = FastAPI(
        title="Echo API",
        version=settings.version,
        description="Organizational memory that speaks up. Contract: docs/API-CONTRACT.md.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        # Any local port too (VS Code "Go Live" picks 5501 when serve.py has 5500). Local pages only.
        allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Writer-Passcode"],
        max_age=600,
    )
    install_transport_security(app)
    errors.install(app)
    for router in (system.router, documents.router, echo.router, memory.router, connectors.router):
        app.include_router(router, prefix="/api")

    mount_ui(app, settings)
    return app


_LOCAL = ("localhost", "127.0.0.1", "[::1]")
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",          # no guessing file types
    "X-Frame-Options": "DENY",                    # the page cannot be framed by another site
    "Referrer-Policy": "no-referrer",             # links never leak the page address
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
HSTS = "max-age=31536000; includeSubDomains"      # browsers use only HTTPS for a year


def install_transport_security(app: FastAPI) -> None:
    """Encryption in transit between the browser and Echo. Render ends TLS in front of the app and says
    how the request arrived in X-Forwarded-Proto: plain HTTP is redirected to HTTPS, HTTPS answers carry
    HSTS so the browser never tries HTTP again, and API answers are never stored by browsers or proxies.
    Requests to localhost (development) are left on HTTP."""

    @app.middleware("http")
    async def transport_security(request: Request, call_next):
        host = (request.headers.get("host") or "").rsplit(":", 1)[0]
        proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip().lower()
        local = host in _LOCAL
        if proto == "http" and not local and "x-forwarded-proto" in request.headers:
            return RedirectResponse(str(request.url.replace(scheme="https")), status_code=308)
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        if proto == "https":
            response.headers["Strict-Transport-Security"] = HSTS
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response


# The website (ui-ux/prototype) is served by this same app, so one deployment is the whole product and the
# page talks to the API at its own address: no CORS setup, no second service. The page is told where the
# API is with one injected line; without it (opened as a file, or the hosted preview) it shows sample data and says it is not connected.
UI_DIR = pathlib.Path(os.environ.get("ECHO_UI_DIR", "")) if os.environ.get("ECHO_UI_DIR") else \
    pathlib.Path(__file__).resolve().parents[2] / "ui-ux" / "prototype"
_API_HERE = "<script>window.ECHO_API = location.origin;</script>"


class _FreshStatic(StaticFiles):
    """CSS and JS are checked with the server on every load (a cheap ETag round trip), so after a deploy
    nobody keeps running an old app.js against the new page."""

    def file_response(self, *args, **kwargs):
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "no-cache"
        return resp


def mount_ui(app: FastAPI, settings: Settings) -> None:
    index = UI_DIR / "index.html"
    if not index.is_file():
        @app.get("/", include_in_schema=False)
        def root() -> dict:
            return {"name": "Echo API", "version": settings.version, "docs": "/docs", "health": "/api/health"}
        return

    page = index.read_text(encoding="utf-8")
    marker = '<script src="js/mock-data.js"'
    page = page.replace(marker, _API_HERE + "\n" + marker, 1) if marker in page else page.replace("</head>", _API_HERE + "</head>", 1)

    @app.get("/", include_in_schema=False, response_class=HTMLResponse)
    def home() -> HTMLResponse:
        return HTMLResponse(page, headers={"Cache-Control": "no-cache"})

    for sub in ("css", "js"):
        if (UI_DIR / sub).is_dir():
            app.mount(f"/{sub}", _FreshStatic(directory=UI_DIR / sub), name=f"ui-{sub}")


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)   # no per-request lines (they show the Qdrant cluster address)
app = create_app()  # building the app does not touch the database; that happens at start-up (lifespan)
