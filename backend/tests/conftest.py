import os
import pathlib
import sys

# Let tests import `core`, `app` and `scripts` from backend/ no matter where pytest is started.
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

# Tests never use the real backend/.env: these made-up values are set first, and
# core.config loads .env without overriding variables that already exist.
TEST_ENV = {
    "ADAPTION_API_KEY": "test-key-not-real",
    "ADAPTION_MODEL": "stack/test-stack",
    "DATABASE_URL": "postgresql://test:test@127.0.0.1:1/test",
    "WRITER_PASSCODE": "test-passcode",
    "CORS_ORIGINS": "http://127.0.0.1:5500",
    # Blank (not absent) so the real backend/.env cannot fill them in: load_dotenv never overrides.
    "ADAPTION_BUDGET_CREDITS": "",
    "QDRANT_URL": "off",          # tests never load the embedding model or reach Qdrant
    "QDRANT_API_KEY": "",
    "ECHO_ENCRYPTION_KEY": "",    # app-level encryption off unless a test turns it on
    "DATABASE_SSLROOTCERT": "",
    **{f"ADAPTION_MODEL_{task.upper()}": "" for task in ("extract", "rewrite", "answer", "verify", "check")},
}
os.environ.update(TEST_ENV)

from scripts.build_pdfs import text_pdf  # noqa: E402


def make_pdf(pages: list[str]) -> bytes:
    """A small text PDF with one page per string; lines split on \\n; "" makes an empty page."""
    return text_pdf([p.split("\n") if p else [] for p in pages])
