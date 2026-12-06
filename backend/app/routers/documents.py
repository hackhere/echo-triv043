"""B9 · Document endpoints (contract #4-#8).

GET    /api/documents                 list, newest source date first (filters: project, source_type, status)
GET    /api/documents/search?q=       Library search: matching documents with a snippet and matching facts
GET    /api/documents/{id}            detail with source text, items and related items
POST   /api/documents          ✍️     upload a file or pasted text → UploadResponse (201)
DELETE /api/documents/{id}     ✍️     204
POST   /api/documents/{id}/discover ✍️ re-run Echo discovery (after discovery_status = "failed")
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile

from app import schemas
from app.deps import require_writer, search_limiter, upload_limiter
from core import db, documents, ingest
from core.errors import EchoError
from core.parse import MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, ParseError

router = APIRouter(tags=["documents"])


@router.get("/documents", response_model=schemas.DocumentList)
def list_documents(project: str | None = None, source_type: str | None = None, status: str | None = None) -> dict:
    return {"documents": documents.list_documents(project, source_type, status)}


@router.get("/documents/search", response_model=schemas.DocumentSearch, dependencies=[Depends(search_limiter)])
def search_documents(q: str = Query(..., min_length=1, max_length=200)) -> dict:
    return {"query": q, "results": documents.search_documents(q)}


@router.get("/documents/{document_id}", response_model=schemas.DocumentDetail)
def get_document(document_id: str) -> dict:
    return documents.get_document(document_id)


@router.post("/documents", status_code=201, response_model=schemas.UploadResponse,
             dependencies=[Depends(require_writer), Depends(upload_limiter)])
def upload_document(
    title: str = Form(..., max_length=200),
    source_type: str = Form(...),
    project: str = Form(..., max_length=60),
    source_date: str | None = Form(default=None),
    text: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> dict:
    data = filename = None
    if file is not None and file.filename:
        data = file.file.read(MAX_UPLOAD_BYTES + 1)
        if len(data) > MAX_UPLOAD_BYTES:
            raise ParseError("too_large", f"The file is larger than the {MAX_UPLOAD_MB} MB limit.")
        filename = file.filename
    return ingest.ingest_document(title=title, source_type=source_type, project=project, source_date=source_date or None,
                                  text=text, filename=filename, data=data)


@router.delete("/documents/{document_id}", status_code=204, dependencies=[Depends(require_writer)])
def delete_document(document_id: str) -> Response:
    documents.delete_document(document_id)
    return Response(status_code=204)


@router.post("/documents/{document_id}/discover", response_model=schemas.AlertList,
             dependencies=[Depends(require_writer), Depends(upload_limiter)])
def rediscover(document_id: str) -> dict:
    if db.fetch_one("select 1 as x from documents where id = %s", (document_id,)) is None:
        raise EchoError("not_found", f"No document with id {document_id}.")
    alerts, status = ingest.run_discovery(document_id)
    if status == "failed":
        raise EchoError("provider_busy", "Echo could not finish the check. Please retry in a minute.")
    return {"alerts": alerts}
