"""Connectors · email and meeting sources (see core/connectors.py).

GET  /api/connectors                 what can be connected and whether it is set up
POST /api/connectors/import    ✍️    import one .eml email or .vtt/.srt transcript → UploadResponse (201)
POST /api/connectors/imap/sync ✍️    import the newest messages of the configured mailbox folder
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, UploadFile

from app import schemas
from app.deps import require_writer, upload_limiter
from core import connectors
from core.parse import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, ParseError

router = APIRouter(tags=["connectors"])


@router.get("/connectors", response_model=schemas.ConnectorList)
def list_connectors() -> dict:
    return {"connectors": connectors.list_connectors()}


@router.post("/connectors/import", status_code=201, response_model=schemas.UploadResponse,
             dependencies=[Depends(require_writer), Depends(upload_limiter)])
def import_file(
    file: UploadFile = File(...),
    project: str = Form(..., max_length=60),
    title: str | None = Form(default=None, max_length=200),
    source_date: str | None = Form(default=None),
) -> dict:
    data = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ParseError("too_large", f"The file is larger than the {MAX_UPLOAD_MB} MB limit.")
    return connectors.import_file(file.filename or "", data, project=project, title=title or None,
                                  source_date=source_date or None)


@router.post("/connectors/imap/sync", response_model=schemas.MailboxSync,
             dependencies=[Depends(require_writer), Depends(upload_limiter)])
def sync_mailbox(body: schemas.MailboxSyncRequest) -> dict:
    return connectors.sync_mailbox(body.project, body.limit)
