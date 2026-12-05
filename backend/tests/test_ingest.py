"""B4 · What the upload pipeline saves, without a database."""
from contextlib import contextmanager

from core import ingest
from core.chunk import chunk_text
from core.parse import ParsedText


def test_chunk_context_is_title_and_project_on_one_line():
    assert ingest.chunk_context(" PM-2026-03: Checkout\n timeouts ", "Beacon") == "PM-2026-03: Checkout timeouts Beacon"
    assert ingest.chunk_context("Notes", "") == "Notes"


def test_every_chunk_is_saved_with_its_documents_title_and_project(monkeypatch):
    seen = []

    class Cursor:
        def execute(self, sql, params=None):
            seen.append((sql, params))

        def executemany(self, sql, rows):
            seen.append((sql, list(rows)))

    @contextmanager
    def transaction():
        yield Cursor()

    monkeypatch.setattr(ingest.db, "transaction", transaction)
    text = "Summary\nCheckout returned 504s at peak.\n\nFix\nSessions opened by the retry wrapper are now always closed."
    meta = ("PM-1: Checkout timeouts", "postmortem", "Beacon", None)
    ingest._save("D99", "hash", ParsedText(text=text), meta, "", chunk_text(text), [], [])

    sql, rows = next((s, p) for s, p in seen if "insert into chunks" in s)
    columns = [c.strip() for c in sql[sql.index("(") + 1:sql.index(")")].split(",")]
    assert rows and {r[columns.index("context")] for r in rows} == {"PM-1: Checkout timeouts Beacon"}
    assert all(r[columns.index("text")] in text for r in rows), "the chunk text itself stays the source text"
