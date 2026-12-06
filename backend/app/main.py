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

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app import errors
from app.routers import connectors, documents, echo, memory, system
from core import db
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
    errors.install(app)
    for router in (system.router, documents.router, echo.router, memory.router, connectors.router):
        app.include_router(router, prefix="/api")

    mount_ui(app, settings)
    return app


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
app = create_app()  # building the app does not touch the database; that happens at start-up (lifespan)
