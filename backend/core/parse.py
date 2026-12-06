"""B3 · Turn an upload into clean text.

PDF (text layer only; scanned PDFs are rejected as no_text), TXT, Markdown, or pasted text.
Limits (docs/API-CONTRACT.md section 1): 200 MB per file (up to 5,000,000 characters of text) and
20,000 characters of pasted text.
Text over the limit is rejected, never silently cut short.

The cleaned text is what gets stored as the document's source_text, so every offset used
later (chunks, quotes, highlights) points into exactly this string.
For PDFs, page_starts records where each page begins so chunks can say "p.2".

Status: built.
"""
from __future__ import annotations

import io
import re
import unicodedata
from dataclasses import dataclass, field

MAX_UPLOAD_MB = 200
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_TEXT_CHARS = 20_000              # pasted text
MAX_FILE_TEXT_CHARS = 5_000_000      # text extracted from an uploaded file: stored, chunked and searchable in full
MIN_TEXT_CHARS = 20          # less than this is treated as "no text"
TEXT_EXTENSIONS = {".txt", ".md", ".markdown"}
PDF_EXTENSIONS = {".pdf"}

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TRAILING_SPACE = re.compile(r"[ \t]+\n")
_MANY_BLANK_LINES = re.compile(r"\n{3,}")
_SPACES_ONLY = {" ": " ", " ": " ", " ": " ", "​": "", "﻿": ""}


@dataclass
class ParsedText:
    text: str
    page_starts: list[int] = field(default_factory=list)   # char offset where each PDF page begins
    pages: int = 0


class ParseError(Exception):
    """Carries an API error code: too_large, unsupported_type or no_text."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def clean(text: str) -> str:
    """Canonical form: NFC, \\n line endings, no control characters, no trailing spaces,
    at most one blank line in a row, no leading/trailing blank space."""
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    for bad, good in _SPACES_ONLY.items():
        text = text.replace(bad, good)
    text = _CONTROL.sub("", text).replace("\t", "    ")
    text = _TRAILING_SPACE.sub("\n", text + "\n")
    text = _MANY_BLANK_LINES.sub("\n\n", text)
    return text.strip()


def _check_length(text: str, limit: int = MAX_TEXT_CHARS) -> None:
    if len(text.strip()) < MIN_TEXT_CHARS:
        raise ParseError("no_text", "No readable text was found.")
    if len(text) > limit:
        raise ParseError(
            "too_large",
            f"The text is {len(text):,} characters; the limit is {limit:,}. "
            "Split it into smaller documents.",
        )


def _decode(data: bytes) -> str:
    if b"\x00" in data[:4096]:
        raise ParseError("unsupported_type", "This file looks binary, not text. Use PDF, TXT or Markdown.")
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _parse_pdf(data: bytes) -> ParsedText:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise ParseError("no_text", "This PDF is password-protected.")
        raw_pages = [page.extract_text() or "" for page in reader.pages]
    except ParseError:
        raise
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise ParseError("unsupported_type", "This PDF could not be read.") from exc

    text, starts = "", []
    for raw in raw_pages:
        page = clean(raw)
        if not page:
            continue
        if text:
            text += "\n\n"
        starts.append(len(text))
        text += page
    if len(text.strip()) < MIN_TEXT_CHARS:
        raise ParseError("no_text", "This PDF has no selectable text (scanned PDFs are not supported).")
    _check_length(text, MAX_FILE_TEXT_CHARS)
    return ParsedText(text=text, page_starts=starts, pages=len(raw_pages))


def parse_upload(filename: str, data: bytes) -> ParsedText:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ParseError("too_large", f"The file is {len(data) / 1048576:.1f} MB; the limit is {MAX_UPLOAD_MB} MB.")
    name = (filename or "").lower().strip()
    ext = name[name.rfind("."):] if "." in name else ""
    if ext in PDF_EXTENSIONS or data[:5] == b"%PDF-":
        if ext and ext not in PDF_EXTENSIONS:
            raise ParseError("unsupported_type", "The file content is a PDF but its name says otherwise.")
        return _parse_pdf(data)
    if ext not in TEXT_EXTENSIONS:
        shown = ext or "(no extension)"
        raise ParseError("unsupported_type", f"{shown} files are not supported. Use PDF, TXT or Markdown.")
    text = clean(_decode(data))
    _check_length(text, MAX_FILE_TEXT_CHARS)
    return ParsedText(text=text)


def parse_paste(text: str, limit: int = MAX_TEXT_CHARS) -> ParsedText:
    text = clean(text or "")
    _check_length(text, limit)
    return ParsedText(text=text)
