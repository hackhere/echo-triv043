# Echo API Contract v1.0

**Status: DRAFT.** It becomes **FROZEN v1.0** once both frontend and backend have reviewed it (target: H0 + 45 min).
**Owners:** backend owner maintains it; frontend owner must approve every change.
**Mock data:** [`contract/examples/`](../contract/examples/). Every response below has an example file. The frontend's mock mode returns these files, and the backend's first stub endpoints return them too.

---

## 1. Basics

| Topic | Rule |
|---|---|
| Base URL | `VITE_API_BASE`, e.g. `http://localhost:8000` locally, the Render URL in production. Every path starts with `/api`. |
| Format | JSON (UTF-8) everywhere, except the upload, which is `multipart/form-data` |
| Dates | `YYYY-MM-DD` for source/effective dates; ISO 8601 UTC for timestamps (`2026-12-05T10:15:00Z`) |
| IDs | Opaque strings. Fixture documents use readable IDs (`D04`, `L1`); items `it_…`, links `lk_…`, alerts `al_…`, runs `run_…` |
| Text | All strings are **plain text**. Render them as text nodes. Never render as HTML (no `dangerouslySetInnerHTML`). |
| Writer mode | Endpoints marked ✍️ need the header `X-Writer-Passcode: <passcode>`. The presenter types the passcode into the UI. Keep it in memory or `sessionStorage` only, never in frontend code or env vars. |
| CORS | The backend allows `http://localhost:5173` and the Vercel production URL (env `CORS_ORIGINS`) |
| Timeouts | Use a **90 s** client timeout. Typical times: upload 15–60 s · ask 3–10 s · check 5–20 s · first request after idle up to ~60 s (free-hosting cold start). |
| Limits | File ≤ 200 MB; text from a file ≤ 5,000,000 chars (facts are read from the first 60,000); pasted text ≤ 20,000 chars; types `.pdf` `.txt` `.md` (`.docx` later); question ≤ 500 chars; history ≤ 6 turns; check text ≤ 5,000 chars |

## 2. Errors

Every non-2xx response has this body:
```json
{ "error": { "code": "provider_busy", "message": "The AI provider is busy. Please retry in 30 seconds.", "retry_after_s": 30 } }
```

| `code` | HTTP | When | Frontend should |
|---|---|---|---|
| `bad_request` | 400 | Missing or invalid field | Show `message` next to the form |
| `unauthorized` | 401 | Missing or wrong writer passcode | Open the writer-mode dialog |
| `not_found` | 404 | Unknown ID | Show "Not found" with a back link |
| `duplicate` | 409 | Same content already uploaded; `details.existing_document_id` is set | Offer to open the existing document |
| `too_large` | 413 | File or text over the limits | Show `message` |
| `unsupported_type` | 415 | File type not allowed | Show `message` |
| `no_text` | 422 | A PDF with no extractable text (e.g. scanned) | Show `message` |
| `rate_limited` | 429 | Too many requests from this client | Disable the button for `retry_after_s` |
| `provider_busy` | 503 | AI provider quota or outage | Show `message` + a retry button (countdown from `retry_after_s`) |
| `internal` | 500 | Anything else | Generic error + retry |

## 3. Endpoints

| # | Method & path | ✍️ | Request | Response | Example file | Used by |
|---|---|---|---|---|---|---|
| 1 | `GET /api/health` | | n/a | `Health` | `health.json` | App shell (warm-up banner) |
| 2 | `POST /api/auth/check` | | `{ "passcode": string }` | `{ "ok": true }` or 401 | n/a | Writer-mode dialog |
| 3 | `GET /api/stats` | | n/a | `Stats` | `stats.json` | Header counters, filter options |
| 4 | `GET /api/documents?project=&source_type=&status=` | | query (all optional) | `{ documents: DocumentSummary[] }` sorted by `source_date` desc | `documents.list.json` | Library |
| 5 | `GET /api/documents/{id}` | | n/a | `DocumentDetail` | `document.D04.json` | Document detail, source viewer |
| 6 | `POST /api/documents` | ✍️ | multipart: `file?`, `text?`, `title`, `source_type`, `project`, `source_date?` | `UploadResponse` (201) | `upload.L1.json` | Upload form |
| 7 | `DELETE /api/documents/{id}` | ✍️ | n/a | 204, no body | n/a | Document detail |
| 8 | `POST /api/documents/{id}/discover` | ✍️ | n/a | `{ alerts: Alert[] }` | n/a | Retry button when `discovery_status = "failed"` |
| 9 | `POST /api/ask` | | `AskRequest` | `AskResponse` | `ask.answered.json`, `ask.not_found.json` | Ask |
| 10 | `GET /api/alerts?review_status=&kind=&trigger_document_id=` | | query (all optional) | `{ alerts: Alert[] }` sorted by `created_at` desc | `alerts.list.json` | Echo feed |
| 11 | `PATCH /api/alerts/{id}` | ✍️ | `{ "review_status": "useful" \| "dismissed" }` | `Alert` | n/a | Alert card buttons |
| 12 | `POST /api/echo-check` | ✍️ | `{ text: string, project?: string }` | `{ matches: Alert[] }` (nothing stored) | `echo-check.C2.json` | Draft Check panel |
| 13 | `GET /api/topics` | | n/a | `{ topics: Topic[] }` | n/a (array of the topic below) | Topic list |
| 14 | `GET /api/topics/{topic_key}` | | n/a | `Topic` | `topic.atlas-launch-date.json` | Timeline panel |
| 15 | `GET /api/reviews?state=pending` | | query | `{ reviews: Review[] }` | `reviews.pending.json` | Review queue |
| 16 | `POST /api/reviews/{link_id}` | ✍️ | `ReviewRequest` | `Review` | n/a | Review dialog |
| 17 | `GET /api/gaps` | | n/a | `{ gaps: Gap[] }` | `gaps.json` | Knowledge-gap tab (SHOULD) |

Example error body: `error.provider_busy.json`.

**Additive endpoints (backend, 5 Dec 2026).** Neither changes the 17 above.

| # | Method & path | ✍️ | Request | Response | Used by |
|---|---|---|---|---|---|
| 18 | `GET /api/usage` | | n/a | Adaption calls, tokens and credits, total and by task | Footer usage line |
| 19 | `GET /api/connectors` | | n/a | `{ connectors: [{ id, name, status: "ready" \| "connected" \| "not_set_up" \| "planned", detail }] }` | Library, "Connected sources" |
| 20 | `POST /api/connectors/import` | ✍️ | multipart: `file` (.eml, .vtt or .srt), `project`, `title?`, `source_date?` | `UploadResponse` (201); title, type and date come from the file | Upload form (file tab) |
| 21 | `POST /api/connectors/imap/sync` | ✍️ | `{ project?: string, limit?: 1-5 }` | `{ folder, imported: [{ document_id, title, alerts }], skipped: [{ message, reason }] }` | "Sync mailbox" button |
| 22 | `GET /api/auth/invite` | ✍️ | n/a | `{ key }` for a team invite link `/#join=<key>`; 404 when links are off (`TEAM_INVITE_KEY=off`) | Writer mode popover, "Copy team invite link" |
| 23 | `GET /api/documents/search?q=` | | query `q` (1-200 chars) | `{ query, results: [{ document: DocumentSummary, match: "title" \| "text" \| "facts", snippet, facts: [{ type, title }] }] }`, best first, at most 20; only documents that contain the words; no model call | Library search box |

**Additive fields on `AskResponse` (backend, 5 Dec 2026).** All three are optional, so older clients are unaffected.
- `answer`: a plain-language reply of 1 to 4 sentences, shown first in the chat. The `claims` stay the evidence: each one is quoted and checked. `answer` is `""` when the status is `not_found`.
- `memory_scope`: `"full_text"` when the model read every document in full (memory under about 120,000 characters), otherwise `"overview"`.
- `documents_read`: how many documents the model was given.

The Ask chat can also add a file to memory. It calls `POST /api/auth/check` for the passcode, then endpoint 7 or 20, so no new endpoint was needed.

**Team invite key and the Echo user guide (6 Dec 2026).** The writer header `X-Writer-Passcode` and `POST /api/auth/check` accept the writer passcode or the team invite key (endpoint 22). `GET /api/documents/GUIDE` returns the built-in Echo user guide (`backend/core/guide.md`) as a `DocumentDetail` with `source_type: "other"` and `project: "Echo"`; Ask can cite it as a source (`document_id: "GUIDE"`) for questions about the website itself. It is not stored, listed or deletable.

## 4. Types (copy into `frontend/src/api/types.ts`; also generated as [`contract/types.ts`](../contract/types.ts))

```ts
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
```

## 5. Behaviour both sides rely on

1. **The backend decides memory state.** The frontend displays `memory_state`, `label` and `review_state` and never calculates them.
2. **Uploading never changes a decision.**
   - A conflicting upload creates a link with `review_state: "pending"` plus an alert with `review_link_id`.
   - The **newer** item gets `memory_state: "pending_review"`. The older decision **stays `current`**.
   - Only `POST /api/reviews/{id}` with `confirm_supersede` makes the old item `superseded`.
3. **Every claim has evidence.**
   - `claims[].evidence[]` is never empty.
   - When `status = "not_found"`, `claims` is empty and `gaps` explains why.
   - `partial` means some parts are answered; show `gaps` under the answer.
   - `conflicting` means the sources disagree; show both sides.
4. **No percentages anywhere.** `strength` is `strong` / `needs_review`. Assumptions are `still_holds` / `changed` / `unknown`.
5. **Quote highlighting:**
   - If `start`/`end` are set, highlight that range in `source_text`.
   - If not, search for `quote.text` and highlight the first match.
   - If there's no match, just show the quote.
6. **`next_check` is advice.** The UI labels it e.g. "Suggested check".
7. **Draft Check results** have `id = null`, `review_status = null` and `trigger.document_id = null`. Reuse the same card component, but hide Useful/Dismiss.
8. **History for follow-ups:** the frontend sends the last ≤ 6 turns. Assistant turns are the plain text of the claims, joined with spaces.
9. **Upload is synchronous.**
   - While waiting, show an indeterminate progress indicator: "Reading → extracting → checking memory (up to a minute)".
   - If `document.discovery_status = "failed"`, show a "Retry Echo check" button (endpoint 8).

## 6. Mock data map (`contract/examples/`)

| Endpoint | File |
|---|---|
| 1 health | `health.json` |
| 3 stats | `stats.json` |
| 4 documents list | `documents.list.json` |
| 5 document detail | `document.D04.json`; for `L1` use `upload.L1.json → document`; any other ID returns `404` (tests the error state) |
| 6 upload | `upload.L1.json` |
| 9 ask | `ask.answered.json`; if the question contains "leave" use `ask.not_found.json` |
| 10 alerts | `alerts.list.json` |
| 12 echo-check | `echo-check.C2.json` |
| 14 topic | `topic.atlas-launch-date.json` |
| 15 reviews | `reviews.pending.json` |
| 17 gaps | `gaps.json` |
| any (error test) | `error.provider_busy.json` |

The mock data uses the fictional Kestrel Labs dataset from [FINAL-PLAN §8](FINAL-PLAN.md#8-dataset-kestrel-labs-fictional). The text is illustrative; the real fixtures are written during the build.

## 7. Change process

- **Additive changes** (a new optional field, a new endpoint) can be made by the backend owner, who tells the frontend owner in chat.
- **Breaking changes** (rename, remove, type change, new required field) need both of you to agree first. Bump the version (v1.1, …) and update this file, the examples and `backend/app/schemas.py` in the same commit.
- The backend implements these types as Pydantic models in `backend/app/schemas.py`, so FastAPI's `/docs` page shows the live contract. If `/docs` and this file disagree, raise it immediately; don't guess.
