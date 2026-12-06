"""Connectors · Bring email and meetings into memory through the normal upload pipeline.

Each connector only turns a message or a recording's transcript into plain text plus a title,
source type and date, then calls ingest.ingest_document, exactly like an upload. So every
connected message is extracted, quoted, searched and checked by Echo discovery like any document,
and the same content twice is refused as a duplicate.

  - Email files (.eml): any mail client can save a message as .eml. Subject → title, Date → source
    date, From/To/Cc become the opening lines, quoted reply lines (">") are left out.
  - Meeting transcripts (.vtt, .srt): Zoom, Google Meet and Teams export these. Timestamps and cue
    numbers are removed and lines become "Speaker: text".
  - Mailbox (IMAP): reads the newest messages of one folder of a mailbox set in backend/.env
    (IMAP_HOST, IMAP_USER, IMAP_PASSWORD, IMAP_FOLDER). Messages are read with BODY.PEEK, so
    nothing in the mailbox changes. Off unless configured. Use a test mailbox: whatever it holds is
    sent to Adaption for extraction and stored in the database.

Status: built.
"""
from __future__ import annotations

import datetime as dt
import html
import imaplib
import os
import re
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from typing import Any

from core import ingest
from core.config import get_settings
from core.errors import EchoError

EMAIL_EXTENSIONS = {".eml"}
TRANSCRIPT_EXTENSIONS = {".vtt", ".srt"}
MAX_SYNC_MESSAGES = 5          # each message is one upload (~15 s); keep a sync inside the UI timeout
IMAP_TIMEOUT_S = 20

PLANNED = (   # shown in the UI so people can see what could be connected next and what it needs
    {"id": "gmail", "name": "Gmail / Google Workspace", "needs": "a Google Cloud OAuth app (gmail.readonly) and its tokens"},
    {"id": "outlook", "name": "Outlook / Microsoft 365", "needs": "an Azure app registration (Mail.Read) and its tokens"},
    {"id": "slack", "name": "Slack channels", "needs": "a Slack app with channels:history and a bot token"},
    {"id": "drive", "name": "Google Drive / OneDrive files", "needs": "an OAuth app with read-only file access"},
)


# ---------------------------------------------------------------- email
class _TextFromHtml(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("script", "style"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("- ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    p = _TextFromHtml()
    p.feed(markup)
    text = html.unescape("".join(p.parts))
    lines = [" ".join(line.split()) for line in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _long_date(d: dt.date) -> str:
    return f"{d.day} {d:%B %Y}"


def email_document(data: bytes) -> dict[str, Any]:
    """An .eml message → {title, source_type, source_date, text}."""
    msg: EmailMessage = BytesParser(policy=policy.default).parsebytes(data)   # type: ignore[assignment]
    subject = " ".join(str(msg["subject"] or "").split()) or "(no subject)"
    sent: dt.date | None = None
    if msg["date"]:
        try:
            sent = parsedate_to_datetime(str(msg["date"])).date()
        except (TypeError, ValueError):
            sent = None
    part = msg.get_body(preferencelist=("plain", "html"))
    body = ""
    if part is not None:
        body = part.get_content()
        if part.get_content_type() == "text/html":
            body = html_to_text(body)
    body = "\n".join(line for line in body.replace("\r\n", "\n").split("\n") if not line.lstrip().startswith(">"))
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    if not body:
        raise EchoError("no_text", "This email has no readable text.")
    head = [subject, "Email" + (f" | {_long_date(sent)}" if sent else "")]
    for name in ("from", "to", "cc"):
        if msg[name]:
            head.append(f"{name.capitalize()}: {' '.join(str(msg[name]).split())}")
    return {"title": subject[:200], "source_type": "email", "source_date": sent.isoformat() if sent else None,
            "text": "\n".join(head) + "\n\n" + body}


# ---------------------------------------------------------------- meeting transcripts
_TIMESTAMP = re.compile(r"^\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}.*$")
_VOICE = re.compile(r"^<v(?:\.[\w.-]+)?\s+([^>]+)>(.*?)(?:</v>)?$")
_TAG = re.compile(r"</?[^>]+>")
_SPEAKER = re.compile(r"^([A-Z][\w.' -]{0,40}):\s+(.+)$")
_DATE_IN_NAME = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


def transcript_lines(raw: str) -> list[tuple[str, str]]:
    """(speaker, text) pairs from WebVTT or SRT; consecutive lines of one speaker are merged."""
    out: list[tuple[str, str]] = []
    block_is_note = False
    for line in raw.replace("\r\n", "\n").split("\n"):
        s = line.strip()
        if not s:
            block_is_note = False
            continue
        if block_is_note or s.startswith(("WEBVTT", "Kind:", "Language:")) or s.isdigit() or _TIMESTAMP.match(s):
            continue
        if s.startswith(("NOTE", "STYLE", "REGION")):
            block_is_note = True
            continue
        speaker, text = "", s
        if m := _VOICE.match(s):
            speaker, text = m.group(1).strip(), m.group(2)
        text = " ".join(_TAG.sub("", text).split())
        if not speaker and (m := _SPEAKER.match(text)):
            speaker, text = m.group(1).strip(), m.group(2)
        if not text:
            continue
        if out and (speaker == out[-1][0] or not speaker):
            out[-1] = (out[-1][0], out[-1][1] + " " + text)
        else:
            out.append((speaker, text))
    return out


def transcript_document(filename: str, data: bytes, title: str | None = None, source_date: str | None = None) -> dict[str, Any]:
    """A .vtt or .srt transcript → {title, source_type, source_date, text}."""
    raw = data.decode("utf-8-sig", errors="replace")
    lines = transcript_lines(raw)
    if not lines:
        raise EchoError("no_text", "This transcript has no spoken lines.")
    stem = re.sub(r"\.(vtt|srt)$", "", filename or "", flags=re.I)
    if not source_date and (m := _DATE_IN_NAME.search(stem)):
        source_date = "-".join(m.groups())
    name = title or " ".join(_DATE_IN_NAME.sub("", stem).replace("_", " ").replace("-", " ").split()).capitalize()
    name = name or "Meeting transcript"
    head = [name, "Meeting transcript"]
    if source_date:
        try:
            head[1] += f" | {_long_date(dt.date.fromisoformat(source_date))}"
        except ValueError:
            pass
    speakers = sorted({s for s, _ in lines if s})
    if speakers:
        head.append("Speakers: " + ", ".join(speakers))
    body = "\n".join(f"{s}: {t}" if s else t for s, t in lines)
    return {"title": name[:200], "source_type": "meeting", "source_date": source_date, "text": "\n".join(head) + "\n\n" + body}


# ---------------------------------------------------------------- import a file (email or transcript)
def file_kind(filename: str) -> str | None:
    ext = (filename or "").lower()
    ext = ext[ext.rfind("."):] if "." in ext else ""
    return "email" if ext in EMAIL_EXTENSIONS else "transcript" if ext in TRANSCRIPT_EXTENSIONS else None


def import_file(filename: str, data: bytes, *, project: str, title: str | None = None,
                source_date: str | None = None) -> dict[str, Any]:
    """Store one .eml/.vtt/.srt file; returns the normal UploadResponse."""
    kind = file_kind(filename)
    if kind is None:
        raise EchoError("unsupported_type", "Connectors import .eml emails and .vtt or .srt meeting transcripts.")
    doc = email_document(data) if kind == "email" else transcript_document(filename, data, title, source_date)
    if title and kind == "email":
        doc["title"] = title
    return ingest.ingest_document(title=doc["title"], source_type=doc["source_type"], project=project,
                                  source_date=source_date or doc["source_date"], text=doc["text"], from_file=True)


# ---------------------------------------------------------------- mailbox (IMAP)
def imap_config() -> dict[str, str] | None:
    get_settings()   # loads backend/.env
    cfg = {k: os.environ.get(f"IMAP_{k.upper()}", "").strip() for k in ("host", "user", "password", "folder")}
    if not (cfg["host"] and cfg["user"] and cfg["password"]):
        return None
    cfg["folder"] = cfg["folder"] or "INBOX"
    return cfg


def sync_mailbox(project: str, limit: int = MAX_SYNC_MESSAGES) -> dict[str, Any]:
    """Import the newest `limit` messages of the configured folder. Already stored messages are skipped."""
    cfg = imap_config()
    if cfg is None:
        raise EchoError("bad_request", "No mailbox is set up. Add IMAP_HOST, IMAP_USER and IMAP_PASSWORD to backend/.env.")
    limit = max(1, min(limit, MAX_SYNC_MESSAGES))
    imported: list[dict[str, Any]] = []
    skipped: list[dict[str, str]] = []
    try:
        with imaplib.IMAP4_SSL(cfg["host"], timeout=IMAP_TIMEOUT_S) as box:
            box.login(cfg["user"], cfg["password"])
            status, _ = box.select(f'"{cfg["folder"]}"', readonly=True)
            if status != "OK":
                raise EchoError("bad_request", f"The mailbox has no folder named {cfg['folder']}.")
            _, found = box.search(None, "ALL")
            ids = (found[0] or b"").split()[-limit:]
            for num in reversed(ids):
                _, parts = box.fetch(num, "(BODY.PEEK[])")
                raw = next((p[1] for p in parts if isinstance(p, tuple)), b"")
                try:
                    out = import_file("message.eml", raw, project=project)
                    imported.append({"document_id": out["document"]["id"], "title": out["document"]["title"],
                                     "alerts": len(out["alerts"])})
                except EchoError as exc:
                    skipped.append({"message": num.decode(), "reason": exc.message})
    except (imaplib.IMAP4.error, OSError) as exc:
        raise EchoError("bad_request", f"Could not read the mailbox ({type(exc).__name__}). Check the IMAP settings.") from exc
    return {"folder": cfg["folder"], "imported": imported, "skipped": skipped}


def list_connectors() -> list[dict[str, Any]]:
    cfg = imap_config()
    return [
        {"id": "email_file", "name": "Email files (.eml)", "status": "ready",
         "detail": "Save a message as .eml in your mail client and import it."},
        {"id": "transcript_file", "name": "Meeting transcripts (.vtt, .srt)", "status": "ready",
         "detail": "Export the transcript from Zoom, Google Meet or Teams and import it."},
        {"id": "imap", "name": "Mailbox (IMAP)", "status": "connected" if cfg else "not_set_up",
         "detail": (f"Reads the newest {MAX_SYNC_MESSAGES} messages in the folder {cfg['folder']}; the mailbox is not changed."
                    if cfg else "Add IMAP_HOST, IMAP_USER, IMAP_PASSWORD and IMAP_FOLDER to backend/.env. Use a test mailbox.")},
        *({"id": p["id"], "name": p["name"], "status": "planned", "detail": f"Needs {p['needs']}."} for p in PLANNED),
    ]
