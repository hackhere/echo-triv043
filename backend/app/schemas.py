"""B9 · Pydantic models that mirror contract/types.ts one to one.

FastAPI uses them to validate requests and to check and document every response at /docs,
so a response that drifts from the contract fails loudly in tests instead of in the UI.
If this file and docs/API-CONTRACT.md disagree, the contract wins.

Status: built.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SourceType = Literal["meeting", "email", "report", "ticket", "postmortem", "adr", "note", "other"]
DocStatus = Literal["processing", "ready", "failed"]
DiscoveryStatus = Literal["done", "failed", "skipped"]
ItemType = Literal["decision", "discussion", "issue", "solution", "event", "project_update", "lesson", "action"]
ApprovalState = Literal["proposed", "approved", "completed", "recommendation", "reported", "unknown"]
MemoryState = Literal["current", "superseded", "pending_review", "none"]
SourceLabel = Literal["current", "superseded", "pending_review", "plan", "completed", "recommendation"]
AnswerStatus = Literal["answered", "partial", "not_found", "conflicting"]
AlertKind = Literal["potential_solution", "prior_decision", "possible_conflict", "related_lesson"]
Strength = Literal["strong", "needs_review"]
AlertReview = Literal["new", "useful", "dismissed"]
AssumptionStatus = Literal["still_holds", "changed", "unknown"]
ScopeMatch = Literal["same", "different", "unclear"]
Relation = Literal["resolves", "revises", "supersedes", "related", "possible_conflict"]
ReviewState = Literal["auto", "pending", "confirmed", "dismissed"]
ReviewAction = Literal["confirm_supersede", "keep_current", "not_related"]


# ---------- shared
class Quote(BaseModel):
    text: str
    start: int | None
    end: int | None
    locator: str | None


class ItemRef(BaseModel):
    id: str
    type: ItemType
    title: str
    statement: str
    document_id: str
    document_title: str
    project: str
    source_date: str | None
    effective_date: str | None
    approval_state: ApprovalState
    memory_state: MemoryState
    quote: Quote


class Alternative(BaseModel):
    option: str
    why_rejected: str | None


class Item(ItemRef):
    topic_key: str | None
    scope: str | None
    rationale: str | None
    alternatives: list[Alternative]
    assumptions: list[str]
    people: list[str]


class Link(BaseModel):
    id: str
    relation: Relation
    review_state: ReviewState
    src_item_id: str
    dst_item_id: str
    explanation: str | None
    reason: str | None
    reviewer: str | None
    reviewed_at: str | None
    effective_date: str | None


# ---------- documents
class DocumentSummary(BaseModel):
    id: str
    title: str
    source_type: SourceType
    project: str
    source_date: str | None
    ingested_at: str
    status: DocStatus
    discovery_status: DiscoveryStatus
    summary: str | None
    item_count: int
    alert_count: int


class Related(BaseModel):
    link: Link
    this_item_id: str
    other: ItemRef


class DocumentDetail(DocumentSummary):
    source_text: str
    error: str | None
    items: list[Item]
    related: list[Related]


class DocumentList(BaseModel):
    documents: list[DocumentSummary]


class SearchFact(BaseModel):
    type: str
    title: str


class SearchResult(BaseModel):
    document: DocumentSummary
    match: Literal["title", "text", "facts"]
    snippet: str
    facts: list[SearchFact]


class DocumentSearch(BaseModel):
    query: str
    results: list[SearchResult]


# ---------- echo
class TriggerRef(BaseModel):
    document_id: str | None
    document_title: str | None
    item_title: str | None
    quote: Quote


class AssumptionCheck(BaseModel):
    assumption: str
    status: AssumptionStatus
    evidence: str | None


class Alert(BaseModel):
    id: str | None
    kind: AlertKind
    strength: Strength
    review_status: AlertReview | None
    created_at: str | None
    trigger: TriggerRef
    prior: ItemRef
    why_relevant: str
    scope_match: ScopeMatch
    assumptions: list[AssumptionCheck]
    next_check: str
    review_link_id: str | None


class AlertList(BaseModel):
    alerts: list[Alert]


class AlertPatch(BaseModel):
    review_status: Literal["useful", "dismissed"]


class EchoCheckRequest(BaseModel):
    text: str = Field(max_length=20_000)
    project: str | None = Field(default=None, max_length=60)


class EchoCheckResponse(BaseModel):
    matches: list[Alert]


class Timings(BaseModel):
    parse: int
    extract: int
    embed: int
    discover: int


class UploadResponse(BaseModel):
    document: DocumentDetail
    alerts: list[Alert]
    warnings: list[str]
    timings_ms: Timings


# ---------- connectors
class Connector(BaseModel):
    id: str
    name: str
    status: Literal["ready", "connected", "not_set_up", "planned"]
    detail: str


class ConnectorList(BaseModel):
    connectors: list[Connector]


class MailboxSyncRequest(BaseModel):
    project: str = Field(default="Inbox", min_length=1, max_length=60)
    limit: int = Field(default=5, ge=1, le=5)


class SyncedMessage(BaseModel):
    document_id: str
    title: str
    alerts: int


class SkippedMessage(BaseModel):
    message: str
    reason: str


class MailboxSync(BaseModel):
    folder: str
    imported: list[SyncedMessage]
    skipped: list[SkippedMessage]


# ---------- ask
class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20_000)


class AskRequest(BaseModel):
    question: str = Field(max_length=2_000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=50)


class Evidence(BaseModel):
    ref: str
    quote: Quote


class Claim(BaseModel):
    text: str
    evidence: list[Evidence] = Field(min_length=1)


class Source(BaseModel):
    ref: str
    document_id: str
    document_title: str
    source_type: SourceType
    project: str
    source_date: str | None
    excerpt: str
    label: SourceLabel | None


class AskResponse(BaseModel):
    run_id: str
    status: AnswerStatus
    standalone_question: str
    claims: list[Claim]
    sources: list[Source]
    gaps: list[str]
    retrieval_mode: Literal["hybrid", "lexical_only"]
    latency_ms: int
    answer: str = ""                                    # plain-language reply; the claims are its evidence
    memory_scope: Literal["full_text", "overview"] = "overview"   # full_text: every document was read in full
    documents_read: int = 0
    forgotten: list[Alert] = Field(default_factory=list)   # echoes linking the cited documents to past knowledge


# ---------- memory
class TimelineEntry(BaseModel):
    item: ItemRef
    links: list[Link]


class Topic(BaseModel):
    topic_key: str
    label: str
    project: str | None
    current_item_id: str | None
    pending_review_count: int
    timeline: list[TimelineEntry]


class TopicList(BaseModel):
    topics: list[Topic]


class Review(BaseModel):
    link_id: str
    relation: Relation
    review_state: ReviewState
    explanation: str | None
    created_at: str
    old_item: ItemRef
    new_item: ItemRef
    reason: str | None
    reviewer: str | None
    reviewed_at: str | None
    effective_date: str | None


class ReviewList(BaseModel):
    reviews: list[Review]


class ReviewRequest(BaseModel):
    action: ReviewAction
    reason: str = Field(max_length=500)
    reviewer: str = Field(max_length=80)
    effective_date: str | None = None


# ---------- misc
class VectorStatus(BaseModel):
    mode: Literal["cloud", "in-app", "off"]
    ready: bool
    model: str | None = None


class EncryptionStatus(BaseModel):
    at_rest: Literal["aes-256-gcm", "off"]       # app-level encryption of stored document text and questions
    db_tls: bool | None = None                   # the connection to the database is encrypted (None: unknown)


class Health(BaseModel):
    status: Literal["ok"]
    db: Literal["ok", "down"]
    version: str
    vectors: VectorStatus | None = None
    encryption: EncryptionStatus | None = None


class Stats(BaseModel):
    documents: int
    items: int
    new_alerts: int
    pending_reviews: int
    projects: list[str]
    source_types: list[SourceType]


class Gap(BaseModel):
    question: str
    count: int
    last_asked_at: str


class GapList(BaseModel):
    gaps: list[Gap]


class UsageByTask(BaseModel):
    task: str
    calls: int
    ok_calls: int
    input_tokens: int
    output_tokens: int
    cost: float


class Usage(BaseModel):
    """Additive (not in contract v1.0): what Echo has spent on Adaption, for the usage panel."""
    calls: int
    input_tokens: int
    output_tokens: int
    cost: float
    budget_credits: float
    models: list[str]
    by_task: list[UsageByTask]
