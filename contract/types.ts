// Echo API contract v1.0 types, extracted from docs/API-CONTRACT.md section 4.
// Copy into frontend/src/api/types.ts. If this file and the contract disagree, the contract wins.

// ---------- enums ----------
export type SourceType = 'meeting' | 'email' | 'report' | 'ticket' | 'postmortem' | 'adr' | 'note' | 'other';
export type DocStatus = 'processing' | 'ready' | 'failed';
export type DiscoveryStatus = 'done' | 'failed' | 'skipped';
export type ItemType = 'decision' | 'discussion' | 'issue' | 'solution' | 'event' | 'project_update' | 'lesson' | 'action';
export type ApprovalState = 'proposed' | 'approved' | 'completed' | 'recommendation' | 'reported' | 'unknown';
export type MemoryState = 'current' | 'superseded' | 'pending_review' | 'none';
export type SourceLabel = 'current' | 'superseded' | 'pending_review' | 'plan' | 'completed' | 'recommendation' | null;
export type AnswerStatus = 'answered' | 'partial' | 'not_found' | 'conflicting';
export type AlertKind = 'potential_solution' | 'prior_decision' | 'possible_conflict' | 'related_lesson';
export type Strength = 'strong' | 'needs_review';
export type AlertReview = 'new' | 'useful' | 'dismissed';
export type AssumptionStatus = 'still_holds' | 'changed' | 'unknown';
export type ScopeMatch = 'same' | 'different' | 'unclear';
export type Relation = 'resolves' | 'revises' | 'supersedes' | 'related' | 'possible_conflict';
export type ReviewState = 'auto' | 'pending' | 'confirmed' | 'dismissed';   // auto = informational link, no review needed
export type ReviewAction = 'confirm_supersede' | 'keep_current' | 'not_related';

// ---------- shared ----------
export interface Quote {
  text: string;              // exact text copied from the document
  start: number | null;      // char offset into that document's source_text (null → find `text` yourself)
  end: number | null;
  locator: string | null;    // e.g. "p.2", "Decision", "para 3"
}

export interface ItemRef {   // compact item, used inside other objects
  id: string; type: ItemType; title: string; statement: string;
  document_id: string; document_title: string; project: string;
  source_date: string | null; effective_date: string | null;
  approval_state: ApprovalState; memory_state: MemoryState;
  quote: Quote;
}

export interface Item extends ItemRef {
  topic_key: string | null; scope: string | null; rationale: string | null;
  alternatives: { option: string; why_rejected: string | null }[];
  assumptions: string[]; people: string[];
}

export interface Link {
  id: string; relation: Relation; review_state: ReviewState;
  src_item_id: string; dst_item_id: string;      // "src supersedes dst", "src resolves dst", …
  explanation: string | null; reason: string | null;
  reviewer: string | null; reviewed_at: string | null; effective_date: string | null;
}

// ---------- documents ----------
export interface DocumentSummary {
  id: string; title: string; source_type: SourceType; project: string;
  source_date: string | null; ingested_at: string;
  status: DocStatus; discovery_status: DiscoveryStatus;
  summary: string | null; item_count: number; alert_count: number;
}
export interface DocumentDetail extends DocumentSummary {
  source_text: string; error: string | null;
  items: Item[];
  related: { link: Link; this_item_id: string; other: ItemRef }[];
}
export interface UploadResponse {
  document: DocumentDetail;
  alerts: Alert[];                  // proactive Echo results — show them immediately
  warnings: string[];               // e.g. "3 extracted items dropped: quote not found in source"
  timings_ms: { parse: number; extract: number; embed: number; discover: number };
}

// ---------- ask ----------
export interface ChatTurn { role: 'user' | 'assistant'; content: string }
export interface AskRequest { question: string; history: ChatTurn[] }   // send last ≤ 6 turns
export interface Claim { text: string; evidence: { ref: string; quote: Quote }[] }   // ref → Source.ref
export interface Source {
  ref: string;                       // "S1", "S2", …
  document_id: string; document_title: string; source_type: SourceType;
  project: string; source_date: string | null;
  excerpt: string; label: SourceLabel;
}
export interface AskResponse {
  run_id: string; status: AnswerStatus; standalone_question: string;
  claims: Claim[]; sources: Source[]; gaps: string[];
  retrieval_mode: 'hybrid' | 'lexical_only'; latency_ms: number;
  answer?: string;                       // plain-language reply (1-4 sentences); the claims are its evidence. '' when not_found
  memory_scope?: 'full_text' | 'overview';   // full_text: the model read every document in full
  documents_read?: number;
}

// ---------- echo ----------
export interface Alert {
  id: string | null;                 // null for Draft Check results (not stored)
  kind: AlertKind; strength: Strength;
  review_status: AlertReview | null; created_at: string | null;
  trigger: { document_id: string | null; document_title: string | null; item_title: string | null; quote: Quote };
  prior: ItemRef;                    // the past knowledge
  why_relevant: string;
  scope_match: ScopeMatch;
  assumptions: { assumption: string; status: AssumptionStatus; evidence: string | null }[];
  next_check: string;                // advice, not fact — label it so in the UI
  review_link_id: string | null;     // set when a decision review was opened → link to Review
}

// ---------- memory ----------
export interface Topic {
  topic_key: string; label: string; project: string | null;
  current_item_id: string | null; pending_review_count: number;
  timeline: { item: ItemRef; links: Link[] }[];      // oldest → newest by effective/source date
}
export interface Review {
  link_id: string; relation: Relation; review_state: ReviewState;
  explanation: string | null; created_at: string;
  old_item: ItemRef; new_item: ItemRef;
  reason: string | null; reviewer: string | null; reviewed_at: string | null; effective_date: string | null;
}
export interface ReviewRequest { action: ReviewAction; reason: string; reviewer: string; effective_date?: string }

// ---------- misc ----------
export interface Health { status: 'ok'; db: 'ok' | 'down'; version: string }
export interface Stats {
  documents: number; items: number; new_alerts: number; pending_reviews: number;
  projects: string[]; source_types: SourceType[];
}
export interface Gap { question: string; count: number; last_asked_at: string }
export interface ApiError { error: { code: string; message: string; retry_after_s: number | null; details?: Record<string, unknown> } }
