"""B9 · Memory endpoints (contract #3, #13-#17) plus the Adaption usage panel.

GET  /api/stats                 header counters and filter options
GET  /api/topics                decision histories
GET  /api/topics/{topic_key}    one timeline, oldest first
GET  /api/reviews?state=        decision reviews (pending by default)
POST /api/reviews/{link_id} ✍️  confirm_supersede | keep_current | not_related
GET  /api/gaps                  questions memory could not answer
GET  /api/usage                 what Echo has spent on Adaption (additive, not in contract v1.0)
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app import schemas
from app.deps import require_writer
from core import db, llm, memory
from core.config import get_settings

router = APIRouter(tags=["memory"])


@router.get("/stats", response_model=schemas.Stats)
def stats() -> dict:
    return memory.stats()


@router.get("/topics", response_model=schemas.TopicList)
def topics() -> dict:
    return {"topics": memory.list_topics()}


@router.get("/topics/{topic_key}", response_model=schemas.Topic)
def topic(topic_key: str) -> dict:
    return memory.topic_timeline(topic_key)


@router.get("/reviews", response_model=schemas.ReviewList)
def reviews(state: str = "pending") -> dict:
    return {"reviews": memory.list_reviews(state)}


@router.post("/reviews/{link_id}", response_model=schemas.Review, dependencies=[Depends(require_writer)])
def review(link_id: str, body: schemas.ReviewRequest) -> dict:
    return memory.apply_review(link_id, body.action, body.reason, body.reviewer, body.effective_date)


@router.get("/gaps", response_model=schemas.GapList)
def gaps() -> dict:
    return {"gaps": memory.gaps()}


@router.get("/usage", response_model=schemas.Usage)
def usage() -> dict:
    summary = llm.usage_summary()
    models = db.fetch_all("select distinct coalesce(response_model, model) as m from llm_calls order by 1")
    return {**summary, "budget_credits": get_settings().budget_credits, "models": [r["m"] for r in models],
            "by_task": [{**r, "cost": round(float(r["cost"]), 6)} for r in summary["by_task"]]}
