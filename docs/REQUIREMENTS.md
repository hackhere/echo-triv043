# Problem-statement requirements and acceptance checks

Source: [problem-statement.pdf](../brief/problem-statement.pdf), all three pages, reviewed 5 December 2026.
Implementation plan: [FINAL-PLAN.md](FINAL-PLAN.md) (v3; supersedes [archive/PLAN.md](archive/PLAN.md)).

**Status:** every row below is a planned acceptance check, not a passed test.
The repository contained only the original README and problem statement before this review.
No implementation, cloud deployment or measured AI results have been verified.
Mark requirements complete only after adding reproducible evidence from the actual application.

Sections 1-2 establish the objective; section 3 contains core functionality; section 5 technical requirements;
section 6 submission deliverables; section 7 rules. Section 4 explicitly describes optional advanced capabilities.
Sections 8-9 give recommended direction and the final challenge, not an additional mandated technology stack.

## Core functionality: PDF page 1

| ID | PDF requirement, paraphrased | Planned implementation | Acceptance evidence needed |
|---|---|---|---|
| 3.1a | Accept information from different organizational sources | B1: files and pasted meeting, email, ticket and report text | Upload a text PDF, a report file and a pasted transcript; all appear in Library |
| 3.1b | Extract and process meaningful uploaded information | B2: validated summaries and typed knowledge items | Inspect correct decision, rationale, issue and event facts against their sources |
| 3.1c | Organize searchable knowledge units | B2/B3: chunks and items with provenance and retrieval indexes | Retrieve a relevant passage by a paraphrased question rather than exact title |
| 3.1d | Support multiple documents and sources | Persistent multi-document corpus | Seed ten documents from several projects; retrieve across them |
| 3.2a | Natural-language questions | Ask view and question service | Ask a full-sentence question successfully |
| 3.2b | Relevant retrieval from multiple sources | Hybrid retrieval and source diversity | Answer a question requiring D03 plus D04 and cite both supporting sources |
| 3.2c | Understand query context | Query rewriting, project/scope and temporal context | Distinguish the event-store decision from the separate sandbox proposal |
| 3.2d | Meaningful answers with original-source references | Claim evidence and source-text viewer | Open each citation to the matching original excerpt and locator |
| 3.2e | Contextual follow-up questions | Bounded conversation history and standalone rewrite | Ask why PostgreSQL was selected, then "Who was involved?" without repeating the subject |
| 3.3a | Preserve decisions, discussions, events and project updates | Explicit item types; persistent sources and records | Inspect D03 discussion, D04 decision, D07 event and L2 project update after storage |
| 3.3b | Connect related information across documents | Related items and evidence-backed relationships | Follow the incident-to-fix link from D01 to D02 and plan/revision links from D05 to D06 |
| 3.3c | Retrieve historical context | Source/effective dates and preserved decision chains | Compare the May launch target with the July revision and December completed-launch answer |
| 3.3d | New information updates or extends existing knowledge | Append new facts; reviewed changes; no automatic overwrite | Add L2 and see a pending re-evaluation of D04; confirm a supported revision in the Atlas fixture and retain both versions |
| 3.4a | Meaningful GenAI extraction, understanding, summarization or generation | Actual model calls in extraction, answering and alert verification | Show real outputs on a new synthetic input, with model configuration recorded |
| 3.4b | Explain AI's contribution to core functionality | AI documentation and trace of pipeline stages | Explain what the model does versus parsing, database search and human review |
| 3.4c | Minimize fabricated or unsupported responses | Claim/evidence validation, refusal and conservative alert wording | Unsupported-question and invalid-support cases abstain or remove unsupported assertions |
| 3.4d | Appropriate source attribution | Source IDs, dates, text locators and verified excerpts | Evidence spans resolve to real source text; support assessed separately from ID validity |
| 3.5a | Intuitive uploading, management and access | Library with upload/paste, list, detail and authorized deletion | A fresh user completes upload, opens a source and removes a test document |
| 3.5b | Simple, efficient retrieval | Focused Ask view with clear progress and errors | Run a question through the UI; measure and report latency |
| 3.5c | Clear answers and supporting information | Answer plus adjacent evidence; partial/conflict/unknown states | Review answer and its sources together without searching the document list manually |

## Technical requirements: PDF page 2

| ID | Requirement | Planned implementation | Acceptance evidence needed |
|---|---|---|---|
| 5.1a | Meaningful GenAI integration | B2/B3/P1 pipeline | Demonstrate inference on previously unseen synthetic text |
| 5.1b | Explain models and techniques | `docs/ai.md` to be written during build | Exact model IDs, embedding configuration, prompts, retrieval approach and fallback behavior documented |
| 5.1c | Appropriate evaluation | 24-case manifest, development/holdout split, human support review | Runnable evaluation plus actual outputs, scores, denominators and limitations |
| 5.1d | Responsible information and output handling | Synthetic corpus, limited logs, backend secrets, source grounding and authenticated mutations | Check no keys in client/repo; prompt-injection case; mutation authorization and deletion tests |
| 5.2a | At least one functional cloud component | Hosted app plus persistent cloud database | Public app URL loads; user performs actual upload/retrieval |
| 5.2b | Demonstrate deployed functionality | Cloud walkthrough in demo | Reproduce core interaction using hosted URL, not only localhost or a health endpoint |
| 5.2c | Explain architecture, reliability and scalability | Architecture/cloud docs and bounded ingestion design | Diagram/data flow; cold-start/failure behavior; persistence; queue/worker scaling path and current limits |
| 5.2d | Discuss resources and cloud cost decisions | Record model usage, app/database/storage choices | Actual prototype usage where available, free-quota assumptions and production cost drivers |
| 5.3 | Justify chosen languages, AI, database, cloud and framework | Stack table in PLAN; final docs updated to actual implementation | Explain why the chosen stack fits the scope and team; remove unused components from final disclosure |

The PDF permits technology choice. It does not require React, FastAPI, Gemini, a graph database,
a particular file extension, a cloud vendor, a paid account, or separate UI/API cloud deployments.

## Submission deliverables: PDF page 2

| ID | Required deliverable | Completion evidence |
|---|---|---|
| 6.1 | Working prototype | All core acceptance flows demonstrated on real implementation |
| 6.2 | Cloud deployment | Accessible functional deployment with documented URL and access instructions |
| 6.3 | Architecture documentation | Components, data flow, persistence, reliability and scaling explained |
| 6.4 | AI implementation explanation | Actual models/techniques and their role, grounding and evaluation described |
| 6.5 | Reproducible demonstration | Sample files, deterministic seed IDs, repeatable seed/reset steps and demo walkthrough |
| 6.6 | Source code and setup instructions | Repository, dependency locks, environment example and fresh setup verification |

## Rules: PDF page 3

| ID | Rule | Completion evidence |
|---|---|---|
| 7a | Disclose existing components, libraries, APIs and third-party tools | Final disclosure reflects components actually used, including code assistants |
| 7b | Respect privacy and security requirements | Synthetic data, protected credentials/mutations, bounded upload and documented retention/deletion |
| 7c | AI development tools allowed subject to event guidelines | Disclose OpenAI Codex (plan review) and Claude Code (planning/implementation); team checks any separately issued organizer conditions |
| 7d | Team can explain and demonstrate implementation | Rehearsal: trace upload, retrieval, evidence validation, discovery and memory review |
| 7e | Follow the event Code of Conduct | Team reads and confirms the actual event Code of Conduct before submission |

The separate event guidelines and Code of Conduct were not supplied. Their detailed requirements cannot be
verified from this PDF alone; do not claim complete event-rule compliance until the team has checked them.

## Advanced capabilities: PDF page 2, section 4

These are suggested, explicitly non-mandatory directions. The 15-hour plan selects a small subset.

| Capability | Scope decision |
|---|---|
| Knowledge graphs | Store simple relationships and show linked sources; defer graph visualization |
| Memory evolution | Include simple append/review/history behavior; defer elaborate temporal graph infrastructure |
| Conflict detection | Include evidence-backed pending conflicts/stale-information example; no automatic replacement |
| Decision intelligence | Include rationale and rejected alternatives where explicitly documented |
| Knowledge discovery | Include upload-triggered forgotten knowledge and applicability checks |
| Personalized retrieval | Defer role-personalized results; basic mutation authorization remains part of responsible deployment |
| Knowledge analytics | Defer dashboard and usage/gap analytics; keep minimal evaluation telemetry |

## Forgotten knowledge discovery: PDF page 2, section 4.1

The brief strongly encourages this feature. The plan deliberately includes its full five-part example as the main demo.

| Capability in the example | Planned proof |
|---|---|
| Identify similarity between a current issue and history | L1 symptom overlap with D01/D02, without asserting an unverified root cause |
| Discover a documented solution | Surface D02 and its recorded remediation |
| Connect different projects/documents | Comet's new issue links to Beacon's prior incident |
| Explain relevance | Card describes matching symptoms, contextual differences and checks still needed |
| Reference original sources | Verified excerpts from L1 and D02 with working source links |

Additional possibilities are optional: revisited decisions and relevant historical lessons are covered;
recurring-problem clustering and broad recommendations are deferred. No external email/chat notification is
needed to show proactivity: an alert automatically created by upload demonstrates discovery without a search query.

## Release gate

Before submission, replace each planned assertion with a passed check, measured result, or explicit remaining gap.
An attractive demo with no evaluation, no historical update, or a nonfunctional cloud deployment does not satisfy
the full mandatory scope. Optional features cannot compensate for missing required deliverables.
