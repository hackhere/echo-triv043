"""B9 · Ask and Echo endpoints (contract #9-#12).

POST  /api/ask               grounded answer with quoted evidence (rate-limited per client)
GET   /api/alerts            Echo feed, newest first (filters: review_status, kind, trigger_document_id)
PATCH /api/alerts/{id}  ✍️   mark an alert useful or dismissed
POST  /api/echo-check   ✍️   Draft Check: match pasted text against memory; nothing is stored
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app import schemas
from app.deps import ask_limiter, check_limiter, require_writer
from core import answer, discover
from core.config import get_settings

router = APIRouter(tags=["ask and echo"])


@router.post("/ask", response_model=schemas.AskResponse, dependencies=[Depends(ask_limiter)])
def ask(body: schemas.AskRequest) -> dict:
    return answer.answer_question(body.question, [t.model_dump() for t in body.history])


@router.get("/alerts", response_model=schemas.AlertList)
def list_alerts(review_status: str | None = None, kind: str | None = None,
                trigger_document_id: str | None = None) -> dict:
    return {"alerts": discover.list_alerts(review_status, kind, trigger_document_id)}


@router.patch("/alerts/{alert_id}", response_model=schemas.Alert, dependencies=[Depends(require_writer)])
def update_alert(alert_id: str, body: schemas.AlertPatch) -> dict:
    return discover.set_alert_status(alert_id, body.review_status)


@router.post("/echo-check", response_model=schemas.EchoCheckResponse,
             dependencies=[Depends(require_writer), Depends(check_limiter)])
def echo_check(body: schemas.EchoCheckRequest) -> dict:
    return {"matches": discover.echo_check(body.text, body.project, get_settings().max_check_chars)}
