"""The built-in Echo user guide (core/guide.md): how the website itself works.

Ask reads it next to the company's documents, so "how does writer mode work?" or "what is an echo?"
gets an answer with quotes like any other. It is not stored in the database: it never appears in
the Library, never triggers echoes and cannot be deleted. GET /api/documents/GUIDE returns it, so a
cited guide quote opens with its highlight like a stored document.
"""
from __future__ import annotations

import functools
import pathlib
from typing import Any

GUIDE_ID = "GUIDE"
GUIDE_TITLE = "Echo user guide"
GUIDE_PROJECT = "Echo"
GUIDE_PATH = pathlib.Path(__file__).with_name("guide.md")


@functools.lru_cache(maxsize=1)
def text() -> str:
    return GUIDE_PATH.read_text(encoding="utf-8").replace("\r\n", "\n").strip() + "\n"


def detail() -> dict[str, Any]:
    """The guide in the DocumentDetail shape."""
    return {
        "id": GUIDE_ID, "title": GUIDE_TITLE, "source_type": "other", "project": GUIDE_PROJECT,
        "source_date": None, "ingested_at": "2026-12-06T00:00:00Z", "status": "ready", "discovery_status": "skipped",
        "summary": "How the Echo website works: pages, adding knowledge, asking, echoes, reviews and writer mode.",
        "item_count": 0, "alert_count": 0, "source_text": text(), "error": None, "items": [], "related": [],
    }
