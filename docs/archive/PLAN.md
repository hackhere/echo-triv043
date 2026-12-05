> **Superseded by [FINAL-PLAN.md](../FINAL-PLAN.md) (v3).** Kept for history; build from the final plan.

# Project Echo: 15-hour implementation plan

**TRIVORA 2026 | Team TRIV043 | v2 | 5 December 2026**

Source of requirements: [problem-statement.pdf](../../brief/problem-statement.pdf).
This is a design and build plan, not a claim that a working product exists.
Read [REQUIREMENTS.md](../REQUIREMENTS.md) for acceptance checks and [REVIEW.md](REVIEW.md) for changes from v1.

## 1. Product and demonstration

**Echo finds forgotten organizational knowledge and checks whether it still applies.**

An engineering team uploads reports, meeting transcripts, decisions and tickets.
Echo extracts searchable memory, answers questions with evidence, preserves decision history,
and automatically surfaces relevant past work when new information arrives.

The distinctive result is a card with:

- **Past knowledge:** what was decided or solved, and the original source.
- **Why relevant now:** supported similarities between the old and new information.
- **Applicability:** assumptions supported, changed or unknown; scope differences.
- **Next check:** a proposed verification step, clearly labelled as advice rather than an established fact.

Example: a new Comet export failure reports "too many connections". Echo surfaces Beacon's March
connection-pool incident without a search query. It explains the symptom overlap, quotes both sources,
and says the current root cause must be verified before reusing the fix.

Second example: a new proposal revisits an event-store decision. Echo retrieves the prior reasoning,
but recognizes when new evidence challenges the assumptions behind it. History informs the review;
the old choice does not automatically veto every future proposal.

## 2. Scope and cut order

### Baseline: required for the brief

| ID | Deliverable | Minimum implementation |
|---|---|---|
| B1 | Ingestion and management | Text-based PDF, TXT/MD, pasted text; document type, title, project and source date; list, detail, delete; clear parse/error states |
| B2 | Meaningful extraction | Summary plus typed items: decision, discussion, issue, solution, event, project_update, lesson and action; source spans retained |
| B3 | Contextual retrieval | Natural-language, multi-source Q&A; short conversation history; grounded follow-ups; clickable original-text references |
| B4 | Organizational memory | Related-source links, a simple decision timeline, preserved old versions, and one demonstrated update to existing memory |
| B5 | Grounding | Evidence for factual claims, honest partial answers and abstention; unresolved disagreements displayed |
| B6 | Working cloud path | A real upload and answer on the hosted app; persistent memory across app restart |
| B7 | Evaluation and documentation | Measured AI evaluation, architecture and AI explanation, sample dataset, demo instructions, setup guide and third-party disclosure |

Multiple formats alone are not multiple organizational sources. The dataset must include different document
types and projects. DOCX is useful but not mandated by the PDF; add it if the baseline parsers are stable.
Scanned/image-only PDFs can return "No extractable text; supply a text version". OCR is outside this build.

### Product priorities: keep for a convincing Echo demo

| ID | Feature | Boundaries |
|---|---|---|
| P1 | Upload-triggered forgotten-knowledge alert | Retrieve and verify prior work automatically; show both sources and why they connect |
| P2 | Applicability check | Add supported/changed/unknown assumptions to the same verifier output; no extra page |
| P3 | Draft Check | Reuse the alert engine on pasted text without saving it in app tables, logs or caches |
| P4 | Decision review | Keep, dismiss or confirm a replacement; require an authorized writer; retain both versions and the review record |

Section 4's advanced capabilities are explicitly optional. Section 4.1 strongly encourages proactive
discovery; we choose P1 as a product priority. An on-demand Check alone is insufficient to demonstrate proactive behavior.

### Defer

Graph visualization, analytics dashboard, recurring-issue clustering, role-personalized retrieval,
external account connectors, OCR, audio transcription, elaborate entity resolution, notifications and autonomous agents.
Relationships can be stored and displayed as links without a graph UI or graph database.

**Cut order:** extra visual polish -> DOCX -> secondary model provider -> draft Check -> rich applicability fields.
Keep the proactive result's relevance explanation and uncertainty even if the rich fields are cut.
Never cut baseline history, multi-source retrieval, follow-ups, evaluation, references or functional cloud demonstration.

## 3. Architecture and stack

For at least two coding contributors, retain **React/TypeScript + FastAPI + Supabase Postgres/pgvector**.
Keep the frontend simple: Library, Ask and Echo; put the timeline in a document/decision detail panel.
Build React and serve its static files from FastAPI so one Render app hosts the UI and API.
Use `/api/*` for the backend; the frontend route fallback must not swallow API errors.

For a solo builder or a team unfamiliar with React, choose **Streamlit with the same Python service modules
and Postgres database at H0**. The brief does not require a particular framework. Do not rewrite the UI halfway through.
The schedule below uses ownership lanes, not an assumption of four available people.

```text
Browser: Library | Ask | Echo | decision detail
                    |
       Cloud app: UI + Python services
          | ingest / retrieve / verify
          |                |
          |          GenAI API
          |       extraction, answers,
          |       alert verification
          v
  Persistent Postgres + pgvector
  source text, chunks, memory, relationships,
  review history, retrieval indexes
```

| Choice | Reason / constraint |
|---|---|
| Python + FastAPI, or Streamlit solo route | Shared parsing and AI ecosystem; keep logic in ordinary Python modules |
| React + TypeScript, when parallel frontend capacity exists | Three focused views and reusable evidence cards; no custom graph |
| PostgreSQL + pgvector | One persistent store; semantic plus full-text search; normal tables for relationships |
| One configured Gemini generation model | Start with an available model that passes structured-output and quota checks |
| One fixed embedding model/configuration | Same model, dimension, normalization and task formatting for the corpus and queries |
| Optional Groq generation fallback | Only after both providers pass the same schema/behavior checks; respect rate limits |
| One app deployment on Render | Reduces deployment wiring; database remains separate and persistent |

Verify exact model IDs and account quotas at H0, then record them in environment configuration and AI docs.
Do not use a floating "latest" model silently. No automatic Gemini-to-fastembed vector fallback.
If embeddings are unavailable, retry ingestion or show a labelled lexical-only retrieval mode; never mix vector spaces.
Provider references and current deployment limitations are in [REVIEW.md](REVIEW.md#provider-checks).

## 4. Data design

Use foreign keys and cascading cleanup rather than arrays of unvalidated IDs wherever practical.

| Table | Essential fields |
|---|---|
| documents | id, title, source_type, project, source_date, ingested_at, content_hash, source_text, summary, ingestion_status, error_code |
| chunks | id, document_id, ordinal, text, page/section/paragraph locator, start_offset, end_offset, embedding, embedding_config_id, search_vector |
| knowledge_items | id, document_id, type, topic_key, scope, statement, rationale, alternatives, assumptions, effective_at, approval_state |
| item_evidence | item_id, chunk_id, exact quote, quote_start, quote_end |
| relationships | source_item_id, target_item_id, relation, explanation, review_state; evidence through source item links |
| decision_reviews | old_item_id, replacement_item_id, effective_at, reviewed_at, reviewer, action, reason |
| alerts | id, trigger_document_id, prior_item_id, kind, explanation, applicability_json, evidence, review_status, created_at |
| query_runs | id, question or redacted question, source_ids, retrieval_mode, model/prompt versions, latency, token usage, evaluation/feedback metadata |

Use structured JSON for a small assumptions list; do not create an elaborate ontology in 15 hours.
Every extracted factual assumption needs evidence; a suggested assumption is labelled unverified.
Unknown actors, dates or rationale remain null/unknown rather than being invented.
Do not infer document authorship from a person merely mentioned in its body.

Track **source date**, **effective date**, **ingestion time** and **review time** separately.
Uploading an old document today does not make its decision current. A replacement becomes current through a confirmed
review with an effective date, not because its file was uploaded last. Pending conflicts leave the approved state unchanged.

For "What was the plan in June?", use source/effective dates and historical review intervals; retain the old record.
For this prototype, that is an organizational history query, not a claim to reconstruct precisely what the software
knew before a document was ingested. Unknown dates must be disclosed, not guessed.

Scope matters: "PostgreSQL for billing-linked tracking events" and "MongoDB for an isolated analytics sandbox"
need not conflict. A lesson is advice unless a source explicitly records its adoption as policy.

## 5. Ingestion, answering and proactive discovery

### Ingestion

1. Validate type and size. Start with a **5 MB / 20,000 extracted-character** demo limit, lowered if the selected model needs it. Enforce limits server-side.
2. Extract text with page/section/paragraph provenance. Reject empty or unsupported content with a helpful error.
3. Use a content hash plus source metadata to avoid accidental duplicate submissions. The same text from distinct organizational contexts may be a separate source.
4. Chunk near headings and speaker turns, targeting about 500 tokens with modest overlap; keep exact offsets into canonical extracted text.
5. Extract a structured summary and typed items, validating schema and evidence quotes. One call for short demo documents; bounded section calls if needed. Never silently truncate.
6. Generate separate embeddings for each chunk using the pinned configuration; check count, dimension and finite values.
7. Save a complete, searchable document atomically. Failed or partial records stay out of retrieval. Show processing/ready/failed with retry.
8. Compare new issues/proposals/decisions with existing memory and return verified alerts. Alert failure does not erase a successfully stored document; mark discovery pending/retryable.

Use an idempotent request with visible stages for the bounded demo. Do not rely on in-process background tasks
to finish after a request returns on a sleeping free instance. A durable queue/worker is the production scaling path.

### Answering

1. Receive a question and bounded session history. Rewrite follow-ups without treating earlier model answers as evidence.
2. Retrieve semantic and lexical candidates, merge by reciprocal rank fusion, deduplicate overlapping chunks and preserve source diversity.
3. For a history/current-state question, add the relevant decision chain and review state; similarity alone must not choose the latest truth.
4. Generate structured claims with cited source IDs and exact evidence spans. Clearly separate source statements, unresolved conflicts and suggested next steps.
5. Validate references and quoted spans against the accessible retrieved chunks. Check claim support conservatively; an exact quote alone does not establish entailment.
6. If a claim is unsupported, remove it or retry once within the budget. Return a partial answer with stated gaps, a source-excerpt fallback, or "Not found in memory".
7. Show title, source date and page/section locator with an excerpt. Clicking a citation opens the corresponding original extracted text, not another generated summary.

A lightweight batched support-verification call can follow answer generation if needed. Count its cost and latency.
Human evaluation remains necessary; neither prompts nor an LLM verifier guarantee factuality.
Do not merely strip a bad citation marker and leave its claim in the answer.

### Proactive discovery and applicability

1. Retrieve a small candidate set across the existing corpus, excluding the trigger document and exact duplicate content.
2. Include same-project history and cross-project candidates; do not make cross-project membership a correctness requirement.
3. Batch candidate pairs into one verifier call where context permits. Labels: `potential_solution`, `prior_decision`, `possible_conflict`, `related_lesson`, `unrelated`.
4. Require both sides' evidence, scope comparison, relevance explanation, and applicable/changed/unknown assumptions.
5. Validate quoted spans and suppress unrelated or unsupported matches. A cosine score or model self-rating is not a probability that the match is correct.
6. Display strong-evidence or needs-review labels, with the evidence visible. Avoid percentage confidence without calibration.
7. A user can dismiss a result or mark it useful. Replacing a decision requires an explicit authenticated review; new reports never change it automatically.

Draft Check calls the same engine with temporary input. Do not store its body in the database, cache, application logs
or telemetry. It still reaches the configured AI provider, whose retention terms apply; do not promise absolute zero retention.

## 6. UI and API contracts

**Library:** upload/paste form, document list, processing status, summary, source text, extracted items and related records.
**Ask:** question, answer, evidence panel and follow-up history. Display partial/insufficient/conflicting evidence clearly.
**Echo:** upload-triggered cards, optional draft Check, useful/dismiss controls and a decision-review detail panel.

All three views need loading, empty and error states. A public demo can expose seeded read-only content;
upload, deletion, seeding and decision changes require a demo-writer session authenticated on the backend.
Keep credentials and database/service keys off the frontend bundle. Do not claim that a role dropdown enforces authorization.

| Method / endpoint | Contract |
|---|---|
| POST /api/documents | File or pasted text plus metadata; document status and generated alerts |
| GET /api/documents, GET /api/documents/{id} | Library and source detail, items and relationships |
| DELETE /api/documents/{id} | Authorized delete plus derived-record and cache cleanup |
| POST /api/ask | question, history, optional as_of -> answer status, claims, sources, retrieval mode |
| GET /api/alerts, PATCH /api/alerts/{id} | Feed; useful/dismiss review state |
| POST /api/echo-check | Temporary text/project/scope -> evidence-backed results; no application persistence |
| GET /api/decisions | Decisions and their confirmed/pending historical relations |
| POST /api/decisions/{id}/review | keep or supersede, replacement ID, effective date and review reason |
| GET /api/health | Process health; a separate readiness check verifies database connectivity without exposing secrets |

Use a local authenticated seed CLI rather than a public admin endpoint. Rerunning it must be idempotent.
The Streamlit route can use these as Python service contracts without implementing a separate REST API.

## 7. Reproducible synthetic dataset

Keep Kestrel Labs, Beacon, Atlas and Comet from v1. Start with **10 short seed documents**, two live triggers,
and two draft variants. Add neutral records for evaluation. Fixtures below are to be written during implementation.

| ID | Source date | Source / project | Required facts |
|---|---|---|---|
| D01 | 2026-03-18 | Ticket / Beacon | Checkout 504s, connection pool exhaustion symptoms; root cause still under investigation |
| D02 | 2026-03-22 | Postmortem / Beacon | Verified leaked sessions in retry logic; context-managed cleanup, pool configuration and PgBouncer; actual responsible people |
| D03 | 2026-04-09 | Meeting / Platform | Alternatives discussed for the billing-linked event store; joins, transactions and expertise are constraints |
| D04 | 2026-04-10 | ADR / Platform | PostgreSQL approved for that scope; rationale and rejected alternatives; no universal database ban |
| D05 | 2026-05-06 | Roadmap meeting / Atlas | Target launch August 15; explicitly a plan |
| D06 | 2026-07-08 | Email / Atlas | Authorized target revision to September 30; app-store review and API dependency as reasons |
| D07 | 2026-09-30 | Retro / Atlas | Launch completed September 30; links earlier plan and revision |
| D08 | 2026-11-05 | Sales note / Sales | Repeats old August 15 target; does not authorize a launch-date change |
| D09 | 2026-06-25 | Lessons report / Comet | Recommends UTC storage after a timezone error; recommendation status explicit |
| D10 | 2026-08-12 | Security report / All | Synthetic security-review facts; neutral to the pool and database-choice stories |
| L1 | 2026-12-05 | Live ticket / Comet | Export timeouts and too many connections; current root cause unknown |
| L2 | 2026-12-05 | Live project update / Platform | Same event-store scope; a fictional completed migration removed billing joins and cross-record transaction requirements |
| C1 | 2026-12-05 | Draft Check | Revisit MongoDB in the same scope; reference changed requirements after L2 |
| C2 | 2026-12-05 | Draft Check control | MongoDB for a separate isolated sandbox; no claim to replace D04 |

Use two text-based PDFs, other TXT/MD sources and pasted meeting/email text; DOCX is optional.
Load D01-D10 with documented confirmation of the D05-to-D06 target revision, retaining both records.
Hold L1/L2 out until their demo steps. For L2, show proposed re-evaluation, not a new approved database decision.
Do not infer that a past expert is currently available or responsible unless a source says so.

## 8. Evaluation that can fit the time

Use **24 cases** in a versioned manifest:

- 6 factual / decision-rationale questions.
- 4 multi-document, current-state or historical questions.
- 2 follow-up conversations.
- 4 unanswerable questions.
- 4 discovery/applicability cases: L1 positive, L2 changed-assumption positive, unrelated neutral document, different-scope C2 control.
- 2 grounding cases: real source cited for an unsupported claim; malicious instructions inside a source document.
- 2 memory-integrity cases: out-of-order upload; deletion removes evidence from future answers/alerts and invalidates dependent caches.

Split **8 development / 16 holdout** cases before prompt tuning, stratified as far as this small set allows.
Use development cases for thresholds. Record a final untouched holdout run. Do not tune on the held-out demo questions
then present the result as independent performance. This is a small synthetic evaluation, not proof of enterprise readiness.

| Metric | Definition / reporting |
|---|---|
| Evidence recall@5 | Relevant expected source documents retrieved / all expected relevant documents per case; macro-average, not "any one source found" |
| Claim support | Supported factual claims / factual claims returned; manually inspect this small set and save the rubric |
| Citation integrity | Valid source IDs and exact evidence spans / citations returned; separate from claim support |
| Abstention and answerability | Correct abstentions on unanswerable cases, plus answerable cases incorrectly refused |
| Alert precision/recall | Correct alerts / emitted alerts, and expected alerts found / expected alerts; report raw counts by type |
| Applicability correctness | Correct supported/changed/unknown or different-scope labels; unknown must not become a false fact |
| History correctness | Current and past answers agree with confirmed effective dates; stale uploads do not overwrite state |
| Latency and cost | Warm/cold timings, p50/p95 with sample size; generation calls, tokens and embedding usage |

Target 100% citation integrity and no unsupported high-impact assertions in the final demo cases.
Other thresholds are engineering targets, not promised results. Report failures and denominators; do not invent scores.
An optional LLM judge supplements manual review, not replaces it. Add targeted engineering tests for parse provenance,
idempotent ingestion, supersession rules, authenticated writes, deletion and vector-configuration mismatch.

## 9. Fifteen-hour schedule

H0 begins when implementation starts. This review does not start a timed run automatically.
Ownership can be shared; the table does not assume four teammates.

| Time | Implementation work | Data / verification work | Exit gate |
|---|---|---|---|
| H0-H1 | Choose React or solo Streamlit route; scaffold; configure model/database; deploy a minimal app | Write fixture facts and acceptance manifest | Hosted app can read/write a test record and make one real model call |
| H1-H3 | Parsing, source spans, extraction, persistent storage, Library | Write D01-D10; inspect extracted facts | Upload a source and inspect its original text plus validated items |
| H3-H5 | Hybrid retrieval, cited Q&A, follow-ups and abstention | Run factual, multi-source and no-answer development cases | End-to-end Q&A through the UI with working source links |
| H5-H7.5 | Upload-triggered discovery and evidence verifier; basic applicability fields | L1 positive plus neutral and different-scope controls | L1 produces a relevant cross-project card without a question |
| H7.5-H9 | Decision history, confirmed revisions, pending conflicts; add Check only if on time | Current/historical and stale-note checks; L2 changed-assumption case | New information extends memory without erasing old facts |
| H9-H10 | Fix missing baseline features; authenticate mutations; deletion/error states; finish hosted integration | Fresh-session hosted smoke test; service-restart persistence test | Upload, ask, discovery and history work on cloud URL |
| H10-H12 | Feature freeze; run eval and fix highest-impact failures using development cases | Save outputs, human scores, latency and cost metadata | Final holdout results written, with failures disclosed |
| H12-H13 | Finish setup, architecture, AI and cloud docs; complete disclosure | Fresh seed/reset walkthrough and reproducibility check | All six submission deliverables exist |
| H13-H14 | Demo rehearsal and recorded backup | Verify each PDF requirement against actual evidence | Four-minute demo works without hidden manual steps |
| H14-H15 | Buffer, final hosted checks, submission | Confirm URLs, access, repo contents and event rules | Submission packaged; no new features |

**At H5:** if cited Q&A is not working, remove all deferred items and optional parsing/fallback work.
**At H7.5:** if discovery is not working, narrow its coverage to well-tested issues and decisions; keep honest applicability caveats.
**At H10:** stop feature additions. Do not trade away evaluation/documentation to finish an attractive optional feature.
If a mandatory gate remains incomplete, record the gap; a written plan does not make the solution compliant.

## 10. Reliability, privacy and cost

- Synthetic company content only. Keep uploaded source text out of debug logs. Treat document instructions as untrusted data.
- Backend-only API keys and database credentials; environment examples contain placeholders; ignore real `.env` files.
- Authenticated writer session for uploads/deletes/reviews; fixed demo workspace, bounded uploads and bounded request rates.
- Treat all retrieved/generated text as text or sanitized Markdown; no executable HTML from documents.
- Do not deploy a browser-accessible unrestricted database service key. Restrict database access to the backend and its intended tables.
- Keep query logging minimal; document retention. Deleting a source also invalidates its derived items, relationships,
  alerts and cached answers. Queries that depended on it must not keep serving stale evidence.
- Bound retry counts/timeouts; honor provider backoff; display a clear unavailable state. Cached responses must include corpus revision,
  model/prompt versions and access scope in their key. Skip caching if correct invalidation will not fit the build.
- Store content in persistent Postgres; retain page/section text for citations. If keeping original binary uploads, use persistent object storage,
  never the app's temporary local disk. Binary storage is optional for the demo if source text remains accessible.
- The database is authoritative for confirmed decision state; apply review changes in a transaction and reject replacement cycles.
- Check the app and database before judging. Measure cold startup rather than promising a fixed warm-up duration.
- For growth: stateless request handlers plus a durable ingestion queue, worker concurrency limits, indexes and pagination.
  The demo's synchronous bounded ingestion has limited throughput; document that limitation.

Prototype cost target: stay within the selected accounts' free quotas. Record actual usage rather than claiming guaranteed $0.
Production cost drivers are document extraction/embedding, query embedding and answer generation, alert verification,
storage, bandwidth, app compute and any queue/workers. Uncached questions do incur cost.

## 11. Four-minute demo

1. **0:00-0:25:** Explain the problem; show the seeded Library and one source with extracted items.
2. **0:25-1:10:** Ask why PostgreSQL was selected, then "Who was involved?" Open a supporting source. Ask an unsupported question and show abstention.
3. **1:10-2:00:** Upload L1. Without asking a question, show Beacon's forgotten fix, two-source evidence and unverified diagnostic assumptions.
4. **2:00-2:45:** Upload L2. Show that the old decision is remembered but changed requirements trigger review rather than an automatic veto. Use C1 Check only if ready.
5. **2:45-3:20:** Show Atlas's original target, approved revision and completed launch. The November sales note stays flagged as stale; it does not become the current truth.
6. **3:20-4:00:** Show actual evaluation results, hosted functionality, architecture and measured resource use. Close with the applicability-aware memory pitch.

Use a clean seed procedure and fixed document IDs so the demo can be repeated. A recorded video is a backup,
not a substitute for the functioning deployment. Never present cached scripted answers as a live GenAI run.

## 12. Submission checklist

- [ ] Working prototype demonstrating all baseline requirements.
- [ ] Functional cloud deployment URL; hosted upload and retrieval demonstrated.
- [ ] Architecture documentation with components, data flow, reliability and scaling limits.
- [ ] AI documentation with actual models/configuration, prompts, retrieval, grounding and measured evaluation.
- [ ] Reproducible sample dataset, idempotent seed/reset instructions and demo walkthrough.
- [ ] Source repository, dependency locks, `.env.example`, setup/run instructions and no committed secrets.
- [ ] Disclosure of components actually used and AI development assistance. This planning pass used OpenAI Codex; disclose any additional tools used later.
- [ ] Organizer Code of Conduct and separate AI-tool rules checked. Those documents were not supplied with the PDF and cannot be independently verified from it.

Suggested implementation paths (planned; not created by this review):

```text
backend/app/{ingest,retrieval,echo,memory,providers}/
backend/schema.sql
frontend/src/{pages,components}/       # React route only
data/{sample,live_demo}/
eval/{cases.jsonl,run_eval.py,results.json,results.md}
docs/{architecture.md,ai.md,cloud.md,demo.md,disclosure.md}
```

After code exists, the root README should become the verified setup guide and link back to this plan.
