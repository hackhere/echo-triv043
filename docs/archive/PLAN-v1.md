# Project Echo — Organizational Memory that Speaks Up

> **TRIVORA 2026 · Team TRIV043 · Master plan (v1, 2026-12-05)**
> Problem statement: [`PROJECT ECHO.pdf`](PROJECT%20ECHO.pdf)
> When code lands, this plan moves to `docs/PLAN.md` and this README becomes the setup guide (deliverable #6).

---

## 1. The idea in one minute

Organizations lose knowledge: decisions get forgotten, solved problems get re-solved, and the *why* behind choices disappears.

Tools like NotebookLM and Microsoft 365 Copilot answer questions **when you ask**. But:

> **You can't search for something you don't know exists.**

**Echo** reverses the direction. It stores what the organization **decided, solved and learned, with history over time**. Whenever new work arrives (a bug report, meeting notes, a proposal), Echo checks it against that history and **tells you before you ask**:

- *"Team A fixed this exact problem in March. Here's the post-mortem."*
- *"This proposal was rejected in April. Here's why."*
- *"This document contradicts an active decision."*
- *"This class of bug has now hit 3 teams."*

**Pitch line:** *NotebookLM answers questions about documents you give it. Echo remembers what your organization decided and why, notices when history is repeating, and tells you before you ask.*

**Target user (for the prototype):** engineering teams. The brief's own example is a dev team. Inputs: bug reports, incident post-mortems, architecture decisions, meeting transcripts, emails, status reports. The design generalizes to any department.

---

## 2. Scope: what we build, in priority order

### MUST (minimum submittable product; ~30% of effort, build it fast)
| # | Feature | Brief § |
|---|---|---|
| M1 | Upload PDF / DOCX / TXT / MD files **and** pasted text, with document type, project and date metadata | 3.1 |
| M2 | AI extraction per document: summary, **knowledge items** (decision, issue, solution, event, lesson, action), people and projects | 3.1, 3.4 |
| M3 | Natural-language Q&A over all documents, with **numbered citations** linking to source snippets | 3.2, 3.4 |
| M4 | Follow-up questions (chat history and query rewriting) | 3.2 |
| M5 | "Not found in memory" refusal when the sources don't support an answer | 3.4 |
| M6 | Document library: list, view extracted items, delete | 3.5 |
| M7 | Backend + frontend deployed to the cloud | 5.2 |

### SHOULD (our differentiators; ~60% of effort)
| # | Feature | Brief § |
|---|---|---|
| S1 | **Echo Alerts (headline feature):** on every upload, compare new issues and decisions with history from *other* projects. Show the match, **why it's relevant**, evidence quotes, source and confidence. | 4.1 |
| S2 | **Echo Check:** paste a draft (proposal, plan, bug description) without saving it and get "the organization already knows this" results | 4.1 |
| S3 | **Decision Ledger + timeline:** each decision records what, why, who, when, rejected alternatives and status (`active` / `superseded`) | 3.3, 4 (Decision Intelligence, Memory Evolution) |
| S4 | **Conflict and outdated-info flags:** a new document contradicts an active decision → flag it → a human confirms → the old decision is marked `superseded` and its history is kept | 3.3, 4 (Conflict Detection) |
| S5 | **Evaluation script** with a golden question set, and the results written up | 5.1 |

### COULD (stretch; cut first if behind)
| # | Feature | Brief § |
|---|---|---|
| C1 | Knowledge graph view (people ↔ projects ↔ decisions ↔ issues) | 4 (Knowledge Graphs) |
| C2 | **Recurring-problem radar:** cluster similar issues across projects | 4.1 |
| C3 | Insights page: document and type counts, most-asked topics, **knowledge gaps** (questions Echo couldn't answer) | 4 (Analytics) |
| C4 | "Viewing as" role selector that filters by document visibility | 4 (Personalized Retrieval) |

**Cut-line rule:** if Checkpoint 2 (§9) isn't green by **H14**, drop C1–C4 and polish S1–S5.

---

## 3. Architecture

```
                 ┌─────────────────────────────────────────┐
  Browser  ───►  │  Frontend: React + Vite (Vercel, free)  │
                 │  Ask · Library · Echo · Decisions · Graph│
                 └────────────────────┬────────────────────┘
                                      │ HTTPS / JSON
                 ┌────────────────────▼────────────────────┐
                 │  Backend: FastAPI (Render, free)        │
                 │                                         │
                 │  Ingest ─► Extract ─► Embed ─► Store    │
                 │                 │                       │
                 │                 ▼                       │
                 │  Echo engine (alerts, conflicts, radar) │
                 │  Retrieval + RAG answerer               │
                 │  llm.py: Gemini ─(429/error)─► Groq     │
                 └───────┬──────────────────────┬──────────┘
                         │                      │
          ┌──────────────▼─────────┐   ┌────────▼─────────────┐
          │ Supabase Postgres      │   │ LLM APIs (free tier) │
          │ + pgvector (free)      │   │ Gemini (primary)     │
          │ docs, chunks, vectors, │   │ Groq   (fallback)    │
          │ items, edges, alerts   │   └──────────────────────┘
          └────────────────────────┘
```

### Data flows

**A. Ingestion** (`POST /api/documents`)
1. Parse the file to text (pypdf / python-docx / plain text) and **hash it to skip duplicates**.
2. Split into chunks of ~600 tokens with ~80 tokens overlap. Respect headings and speaker turns.
3. Embed the chunks in a batched call.
4. Make **one LLM call per document** that returns validated JSON: summary, knowledge items, entities, relations.
5. Resolve entities: normalize names and match aliases ("Priya", "P. Raman" → *Priya Raman*).
6. Store everything, then **run the Echo engine on the new knowledge items** (flow C).

**B. Question answering** (`POST /api/ask`)
1. If there's chat history, rewrite the follow-up into a standalone question.
2. Hybrid retrieval: pgvector similarity on chunks and knowledge items, plus Postgres full-text search, merged with reciprocal rank fusion → top ~8.
3. Add decision status and dates so the model knows what is **current** and what has been **superseded**.
4. One LLM call with strict rules: use only the sources, cite each claim as `[S#]`, and say "not found in memory" when the sources aren't enough.
5. **Server-side citation check:** drop invalid `[S#]` references. If nothing valid is left, mark the answer *low confidence*.
6. Return the answer, the sources (title, date, snippet, link) and related alerts.

**C. Echo engine** (runs after ingest, and for `POST /api/echo-check`)
1. For each new issue, decision or proposal, run a vector search over **older** items, excluding the same document and preferring other projects.
2. Keep candidates above a similarity threshold (start at ~0.75, tune on the dataset) → top 5.
3. Make **one LLM "verifier" call** that labels each pair `forgotten_solution | past_decision | contradicts | recurring | unrelated`. It must give an explanation, quote evidence from both sides and assign a confidence.
4. Keep pairs labelled anything other than `unrelated` with confidence ≥ threshold → create an **alert** and graph **edges** (`similar_to`, `solves`, `contradicts`).
5. For `contradicts` against an `active` decision, show **Supersede?** in the UI. A human confirms → set `status=superseded` and `superseded_by` (history kept).

---

## 4. Tech stack (all free, no credit card)

| Layer | Choice | Why |
|---|---|---|
| LLM (primary) | **Google Gemini API**: the current free "Flash" model listed in AI Studio | Strong quality, JSON output, generous free tier |
| LLM (fallback) | **Groq**: a large open model on its free tier | Free and very fast; takes over on rate limits |
| Embeddings | Gemini embedding model (check AI Studio for the current one), **fastembed** as local backup | Keeps the Render server light; same model for docs and queries |
| Database + vectors | **Supabase** Postgres + `pgvector` | One store for text, vectors, items, graph edges and alerts; persistent |
| Backend | **Python 3.11 + FastAPI**, Pydantic | Best AI and parsing libraries; typed JSON validation |
| Frontend | **React + Vite + TypeScript + Tailwind**; `react-force-graph` for the graph | Fast to build, polished UI |
| Hosting | **Render** (API), **Vercel** (UI) | Free, deploys from GitHub on push |
| Fallback route | Streamlit on Streamlit Community Cloud | Only if we lose the frontend person |

**Avoid:** Hugging Face Spaces (free compute reportedly needs PRO since mid-2026), GCP/AWS (card required), OpenRouter free models (50 requests/day).

---

## 5. Data model (Supabase / Postgres)

```sql
documents      (id, title, source_type, project, authors[], doc_date, uploaded_at,
                content_hash, raw_text, summary, visibility)
                -- source_type: meeting | email | report | ticket | postmortem | adr | note

chunks         (id, document_id, idx, text, section, embedding vector(768), tsv tsvector)

knowledge_items(id, document_id, chunk_id, type, title, content, reasoning,
                alternatives jsonb, status, item_date, project, people[],
                embedding vector(768), superseded_by)
                -- type:   decision | issue | solution | event | lesson | action
                -- status: active | superseded | open | resolved

entities       (id, name, type, aliases[])          -- person | project | team | technology

edges          (id, src_kind, src_id, dst_kind, dst_id, relation,
                evidence_chunk_id, confidence)
                -- authored | works_on | decided | mentions | solves |
                -- similar_to | supersedes | contradicts

alerts         (id, trigger_document_id, kind, item_ids[], explanation,
                evidence jsonb, confidence, status, created_at)
                -- kind:   forgotten_solution | past_decision | conflict | recurring
                -- status: new | useful | dismissed

query_log      (id, question, answer, cited_chunk_ids[], found boolean,
                latency_ms, feedback, created_at)   -- powers Insights + gaps
```
Indexes: HNSW on both `embedding` columns, GIN on `tsv`. The vector size **must match the embedding model**; set it once in `schema.sql`.

---

## 6. API (FastAPI)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/documents` | Upload a file or text + metadata → ingest → returns the document **and any alerts raised** |
| `GET` | `/api/documents` · `/api/documents/{id}` | Library list and detail (with extracted items) |
| `DELETE` | `/api/documents/{id}` | Remove a document and everything derived from it |
| `POST` | `/api/ask` | `{question, history[]}` → `{answer, sources[], confidence, related_alerts[]}` |
| `POST` | `/api/echo-check` | `{text}` → alerts (nothing stored) |
| `GET` / `PATCH` | `/api/alerts` · `/api/alerts/{id}` | Echo feed; mark an alert useful or dismissed |
| `GET` | `/api/decisions?topic=` | Decision ledger and timeline |
| `POST` | `/api/decisions/{id}/supersede` | Human confirms an old decision is replaced |
| `GET` | `/api/graph` | Nodes and edges for the graph view |
| `GET` | `/api/insights` | Stats, recurring clusters, knowledge gaps |
| `POST` | `/api/admin/seed` | Load the sample dataset (admin token) |
| `GET` | `/api/health` | Health check for Render and the warm-up before the demo |

---

## 7. AI design and responsible handling

**Where GenAI is used** (each use is something the system needs, not decoration):
1. **Extraction:** unstructured text → structured knowledge items (decisions with reasoning and alternatives, issues with root cause and fix).
2. **Query understanding:** rewriting follow-up questions using chat history.
3. **Grounded answering:** RAG with forced citations.
4. **Echo verification:** judging whether a similar-looking past item is *actually* relevant, and explaining why.
5. **Summaries:** per-document summaries and cluster names for the recurring-problem radar.

**Keeping answers grounded:**
- Answers come **only** from retrieved sources. The prompt requires a `[S#]` citation for every claim.
- Citations are **checked server-side**. Answers with no valid citation are shown as *low confidence*.
- Echo alerts must **quote evidence from both documents** and show a confidence score. Low-confidence matches are hidden.
- The AI **suggests** that a decision is superseded; **a human confirms** it, and old versions are never deleted.
- Extraction output is validated with Pydantic and retried once on bad JSON.

**Privacy and safety:**
- The demo uses **only synthetic company data**. Google's terms say free-tier API content may be used to improve their products, so real organizational data would need a paid or self-hosted model. We'll say this in the pitch.
- API keys stay in backend `.env` / Render environment variables only. They are never in frontend code or git.
- Every question, answer and set of cited sources is logged for auditability (`query_log`).
- Optional: redact emails and phone numbers at ingest.

---

## 8. Evaluation plan (required by brief §5.1)

`eval/golden.jsonl`: about 25 hand-written cases built on the sample dataset:
- 12 single-document factual questions (with expected source document IDs and key facts)
- 6 multi-document / "why" / "when did this change" questions (they test the decision ledger and history)
- 5 **unanswerable** questions (Echo must refuse)
- Ground truth for alerts: the 3 live-demo triggers should fire specific alerts, and 3 neutral documents should fire none

`python eval/run_eval.py` → writes `eval/results.md`:

| Metric | How | Target |
|---|---|---|
| Retrieval Recall@5 | Expected document appears in the top 5 sources | ≥ 0.85 |
| Faithfulness | An LLM judge (Groq, to spread the load) checks that each claim is supported by the cited text | ≥ 0.90 |
| Citation validity | Share of `[S#]` citations that point to a real retrieved source | 1.00 |
| Refusal accuracy | Unanswerable questions → "not found in memory" | ≥ 0.80 |
| Echo precision / recall | Alerts fired compared with the planted ground truth | Precision ≥ 0.8, recall = 3/3 |
| Latency | p50 for `/ask` | < 5 s |

We report honest numbers, including failures, and use them to tune the thresholds.

---

## 9. 24-hour timeline

H0 is when we start. 🏁 marks a checkpoint the whole team verifies together.

| Hours | P1 AI/Backend lead | P2 Backend/Data | P3 Frontend | P4 Data, Eval & Pitch |
|---|---|---|---|---|
| **0–1** | Accounts, keys, repo layout | Supabase project, `schema.sql`, pgvector | Vite + Tailwind skeleton → **deploy "hello" to Vercel** | Write the storylines (§10) |
| **1–3** | `llm.py` (Gemini→Groq fallback, JSON mode, cache), `embeddings.py` | Parsers + chunker; FastAPI skeleton → **deploy "hello" to Render** | Layout, nav, Library page (mock data) | Write the 18 seed documents |
| **3–7** | Extraction prompt + Pydantic schema; RAG answerer with citations | `/documents` ingest pipeline, hybrid search SQL, seed endpoint | Ask page: chat + sources panel; upload dropzone | Finish dataset + 3 live-trigger documents; start the golden set |
| 🏁 **H7** | **Checkpoint 1:** seed data ingested; ask a question through the UI and get a cited answer | | | |
| **7–12** | **Echo engine:** candidate search + verifier prompt + alerts | Alerts, echo-check and decisions endpoints; entity resolution | Echo feed page + Echo Check box; alert cards with evidence | Golden set done; `run_eval.py` skeleton |
| 🏁 **H12** | **Checkpoint 2:** upload the live bug report → the forgotten-solution alert appears in the UI | | | |
| **12–15** | Conflict detection + supersede flow; tune thresholds on the dataset | Graph edges + `/graph`; `/insights` (recurring radar) | Decisions timeline page; supersede button | Start `docs/architecture.md`, `docs/ai.md` |
| **15–17** | Prompt hardening, refusal behaviour | Deploy backend for real; seed the cloud DB | Graph page; Insights page (if not cut) | Slides draft; `docs/cloud.md` (cost and scaling) |
| 🏁 **H17–19** | **Checkpoint 3:** full demo works on the **cloud URLs**. Everyone runs the demo script once. | | | |
| **19–21** | Run the eval and fix the worst failures | Reliability: retries, error messages, `/health` | UI polish, loading/empty/error states | Write eval results into docs; README setup section |
| **21–22** | 🧊 **Feature freeze.** Bug fixes only. | | | |
| **22–23** | Demo rehearsal ×3 | | | **Record a backup demo video** |
| **23–24** | Buffer → submit | | | |

**Fewer than 4 people?** P2's work splits between P1 and P3, and everyone shares P4's work. **Sleep:** stagger 2–3 hour naps in pairs, never both backend people at once.

---

## 10. Sample dataset: "Kestrel Labs" (fictional)

A fictional logistics SaaS company with three projects, covering Jan–Nov 2026. "Today" in the demo is Dec 2026.
- **Projects:** *Beacon* (payments service) · *Atlas* (customer mobile app) · *Comet* (analytics and reporting)
- **People (fictional):** Priya Raman (Payments lead), Sam Okafor (SRE), Lena Fischer (CTO), Diego Alvarez (Mobile lead), Mei Tanaka (Product), Arjun Mehta (Data engineer), Rohan Iyer (Analyst), Aisha Khan (Sales)

### Planted storylines (these drive the demo and the evaluation)
| # | Storyline | Seed documents | Live trigger | Expected Echo response |
|---|---|---|---|---|
| **S1** | **Forgotten fix:** Beacon checkout timeouts in Mar, caused by leaked DB connections in retry logic exhausting the pool. Fixed with context-managed sessions, pool tuning and PgBouncer. | Incident ticket (Mar 18), post-mortem PM-2026-03 (Mar 22) | `L1` Comet bug report (Dec): nightly export jobs time out, "too many connections" | **Forgotten solution:** links the March post-mortem, explains the shared root cause, suggests asking Priya Raman |
| **S2** | **Rejected decision:** in Apr the team compared MongoDB and PostgreSQL for tracking events and chose PostgreSQL (needs joins with billing, transactions, team expertise). | Architecture review transcript (Apr 9), ADR-007 (Apr 10) | `L2` Echo Check: draft "Move tracking events to MongoDB for schema flexibility" | **Past decision:** ADR-007 rejected this, gives the reasons, asks whether they still hold |
| **S3** | **Decision evolution + outdated info:** Atlas launch set for Aug 15 (May), moved to Sep 30 (Jul email), launched Sep 30 (retro). Sales notes in Nov still say Aug 15. | Roadmap meeting (May 6), email (Jul 8), launch retro (Sep 30), sales notes (Nov 5) | (in seed) | **Conflict / outdated** alert on the sales notes; the timeline shows Aug 15 → Sep 30 |
| **S4** | **Recurring problem + unused lesson:** timezone bugs in Atlas (Jan), Comet (Jun) and Beacon (Oct). A Jun lessons-learned doc said "store UTC, convert at display", and nobody adopted it. | 3 bug tickets, lessons-learned LL-2026-06 | `L3` Comet meeting notes (Dec): "store export timestamps in local time for readability" | **Conflict** with LL-2026-06 plus **recurring problem:** "this bug class has hit 3 teams" |

### Document list
`data/sample/`: 18 seed documents. Mix of formats: mostly `.txt`/`.md`, at least 2 PDFs and 1 DOCX to show multi-format parsing.

| # | Date | Type | Project | Title |
|---|---|---|---|---|
| 01 | 2026-01-14 | ticket | Atlas | Delivery ETA shown in wrong timezone (S4) |
| 02 | 2026-02-10 | meeting | All | Q1 engineering all-hands transcript |
| 03 | 2026-03-04 | meeting | Beacon | Sprint planning transcript |
| 04 | 2026-03-18 | ticket | Beacon | Checkout intermittent 504s under load (S1) |
| 05 | 2026-03-22 | postmortem | Beacon | PM-2026-03: DB connection pool exhaustion (S1) |
| 06 | 2026-04-09 | meeting | Platform | Architecture review: event store DB choice (S2) |
| 07 | 2026-04-10 | adr | Platform | ADR-007: PostgreSQL for tracking events (S2) |
| 08 | 2026-05-06 | meeting | Atlas | Roadmap meeting: launch target Aug 15 (S3) |
| 09 | 2026-05-20 | email | Atlas | Push-notification vendor selection thread |
| 10 | 2026-06-03 | report | Comet | Project charter / kickoff |
| 11 | 2026-06-17 | ticket | Comet | Daily report off by one day (S4) |
| 12 | 2026-06-25 | report | All | LL-2026-06 lessons learned: store all timestamps in UTC (S4) |
| 13 | 2026-07-08 | email | Atlas | Launch moved to Sep 30: app-store review + Beacon API dependency (S3) |
| 14 | 2026-07-22 | report | All | Weekly status report |
| 15 | 2026-08-12 | report | All | Security review notes |
| 16 | 2026-09-30 | report | Atlas | Launch retrospective (S3) |
| 17 | 2026-10-07 | ticket | Beacon | Invoices dated one day early (S4) |
| 18 | 2026-11-05 | note | Sales | Enablement notes, still saying "Atlas launches Aug 15" (S3) |

`data/live_demo/`: held back and uploaded live: `L1` Comet export timeouts · `L2` MongoDB proposal text · `L3` Comet timestamp meeting notes.

---

## 11. Staying within free tiers

1. **Extract once at upload and store the result.** A question costs exactly 1 LLM call (2 for follow-ups).
2. **One extraction call per document**, not one per chunk. Embeddings are batched.
3. **Seed the cloud DB before judging.** The live demo only spends about 10 calls.
4. `llm.py` **falls back automatically** to Groq on 429 or 5xx errors, with retry and backoff.
5. **Cache** LLM responses by prompt hash (a `llm_cache` table). Repeated demo questions cost nothing.
6. **Warm Render** by opening `/api/health` 2 minutes before the demo, because the free tier sleeps after 15 minutes idle.

---

## 12. Repository layout

```
TRIV043/
├── README.md                 ← this plan (→ docs/PLAN.md later)
├── PROJECT ECHO.pdf
├── backend/
│   ├── app/
│   │   ├── main.py           FastAPI app + routes
│   │   ├── config.py         settings from env
│   │   ├── db.py             Postgres / pgvector access
│   │   ├── llm.py            Gemini → Groq fallback, JSON mode, cache
│   │   ├── embeddings.py
│   │   ├── ingest/           parsers.py · chunker.py · extractor.py · entities.py
│   │   ├── retrieval.py      hybrid search + RAG answer + citation check
│   │   ├── echo.py           alerts · conflicts · recurring radar
│   │   ├── graph.py
│   │   └── prompts/          extraction.md · answer.md · echo_verify.md
│   ├── schema.sql
│   ├── requirements.txt
│   └── .env.example
├── frontend/                 Vite + React + TS + Tailwind
│   └── src/pages/            Ask · Library · Echo · Decisions · Graph · Insights
├── data/
│   ├── sample/               18 seed documents
│   └── live_demo/            L1–L3
├── eval/                     golden.jsonl · run_eval.py · results.md
└── docs/                     architecture.md · ai.md · cloud.md · demo.md
```

---

## 13. Demo script (about 4 minutes)

1. **Problem (20 s):** "Your company already solved half the problems it's working on today. Nobody remembers."
2. **Library (20 s):** 18 documents from 9 months, 3 projects, mixed formats. Open one and show the extracted decisions and issues.
3. **Ask (40 s):** "Why did we choose PostgreSQL for tracking events?" → cited answer. Follow-up: "Who was involved?" Then "When is Atlas launching?" → answers *Sep 30* and notes that *Aug 15 was superseded*.
4. **Echo Alert, the key moment (60 s):** upload `L1` (Comet export timeouts) → alert: *"Beacon solved this in March"*, with evidence quotes and the post-mortem link.
5. **Echo Check (30 s):** paste the MongoDB proposal → *"Rejected in ADR-007 on 10 Apr. Reasons: … Do they still hold?"*
6. **Conflicts + history (30 s):** upload `L3` → conflict with the UTC lesson plus *"this bug has hit 3 teams"*. Show the Decisions timeline and the supersede flow.
7. **Graph / insights (20 s, if built).**
8. **Close (20 s):** evaluation numbers, $0 cloud cost, pitch line.

**Backup:** a recorded video of the same script, plus the ability to run locally if Wi-Fi or an API fails.

---

## 14. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Free LLM rate limits during build or demo | Fallback provider, cache, pre-seeded DB, run evals on Groq |
| Extraction returns malformed JSON | JSON output mode + Pydantic validation + one retry |
| Echo alerts are noisy or miss matches | LLM verifier step, tuned thresholds, planted ground truth to measure against |
| Render cold start (~1 min) | Warm `/api/health` before judging |
| Supabase connection limits | Use the pooled connection string; one shared connection pool |
| Running out of time | Cut-line at H14; feature freeze at H21 |
| Demo-day network or API failure | Backup video + local run |

---

## 15. Judge Q&A prep

- **"How is this different from NotebookLM / Copilot?"** Those tools are built around answering what you ask about sources you pick. Echo is built around the organization's *decisions over time* and **pushes** relevant history when new work arrives. You can't search for what you don't know exists.
- **"How do you prevent hallucinations?"** Retrieval-only answers, enforced citations checked server-side, refusal when unsupported, evidence quotes on alerts, a human confirms supersedes. See the faithfulness score in `eval/results.md`.
- **"How does it scale?"** The API is stateless, so it scales horizontally. pgvector HNSW indexes. At scale, ingestion moves to a background queue and workers. Costs grow with the number of documents ingested, not with the number of questions.
- **"What does it cost?"** $0 for the prototype (free tiers). Production estimate in `docs/cloud.md`.
- **"What about privacy?"** Synthetic data only. Keys stay server-side. Real deployments need a paid or self-hosted model so data isn't used for training. Role-based visibility is designed in (C4).
- **"Which parts did you build vs. reuse?"** See the disclosure list below.

---

## 16. Deliverables checklist (brief §6)

- [ ] **Working prototype:** MUST + SHOULD features running end-to-end
- [ ] **Cloud deployment:** API on Render, UI on Vercel, DB on Supabase; public URLs in the README
- [ ] **Architecture documentation:** `docs/architecture.md` (components, data flow, diagrams)
- [ ] **AI implementation:** `docs/ai.md` (models, prompts, RAG, Echo engine, evaluation, responsible AI)
- [ ] **Reproducible demo:** `data/sample` + `/api/admin/seed` + `docs/demo.md` + backup video
- [ ] **Source code:** repo with setup instructions, `.env.example`, no secrets committed

## 17. Disclosure of third-party components (brief §7)

Google Gemini API · Groq API · Supabase (Postgres, pgvector) · Render · Vercel · FastAPI · Pydantic · pypdf · python-docx · fastembed · React · Vite · Tailwind CSS · react-force-graph · AI development assistant used: Claude Code.

## 18. First 30 minutes: sign-up checklist

- [ ] GitHub repo created, all members added
- [ ] Google AI Studio → Gemini API key; note the current free Flash and embedding model names and their limits
- [ ] Groq console → API key; note the free model name and its limits
- [ ] Supabase → new project → enable the `vector` extension → copy the pooled connection string
- [ ] Render + Vercel → sign in with GitHub
- [ ] Keys shared privately, **never committed**. Put them in `backend/.env` (gitignored).
