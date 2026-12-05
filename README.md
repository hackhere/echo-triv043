# Project Echo: organizational memory that speaks up

**TRIVORA 2026 | Team TRIV043 | Updated 5 December 2026**

> Echo finds the decision or fix your team forgot, shows why it matters now,
> and says what to check before reusing it.

The UI is a clickable prototype running on mock data. The backend modules are laid out but not yet built.
No working application, cloud deployment or evaluation scores are claimed yet.

## Folders

| Folder | What is in it |
|---|---|
| [brief/](brief/) | The hackathon brief ([problem statement](brief/problem-statement.pdf)) and our [market research](brief/market-research.pdf) |
| [docs/](docs/) | The build plan, requirements checklist, API contract, frontend plan and handbook. Older plans are in [docs/archive/](docs/archive/) |
| [ui-ux/](ui-ux/) | The Echo interface: [prototype source](ui-ux/prototype/), the [single-file build](ui-ux/dist/echo-ui.html), the build tool and design references. See [ui-ux/README.md](ui-ux/README.md) |
| [contract/](contract/) | Response types ([types.ts](contract/types.ts)) and [mock responses](contract/examples/). The UI runs on these and the backend must return the same shapes |
| [backend/](backend/) | FastAPI service, split into modules B1–B12. See [backend/README.md](backend/README.md) for the module map and status |
| [data/](data/) | The fictional Kestrel Labs documents: 10 for the seed, plus live-demo uploads, Draft Check texts and one evaluation document. See [data/README.md](data/README.md) |

## Read these first

- **[Final build plan](docs/FINAL-PLAN.md).** Scope, architecture, dataset, evaluation, schedule and demo. "Update 2" at the top lists what changed since: the new UI, Adaption as the AI provider, and search without embeddings.
- **[backend/README.md](backend/README.md).** The backend modules, what each needs and the build order.
- **[ui-ux/README.md](ui-ux/README.md).** How to open and rebuild the UI, and the design rules.
- [API contract](docs/API-CONTRACT.md): the 17 endpoints and their response shapes.
- [Requirements checklist](docs/REQUIREMENTS.md): every requirement in the brief mapped to an acceptance check.
- [Frontend handbook](docs/frontend-handbook.html) (open in a browser): the problem, the plan, the contract and all mock data on one page.
- History only: [archive/](docs/archive/) holds the v1 and v2 plans and the review that led to v3.

## What Echo does

Three views: **Library, Ask and Echo**, plus a decision history for each topic.

1. Upload documents or paste text. Echo extracts decisions, issues, fixes and lessons, each tied to an exact quote.
2. Ask questions across all sources, with follow-ups. Questions can be specific ("Why did we choose PostgreSQL?") or broad: a project, a person, a meeting, or what memory holds. Every claim shows its evidence. If memory has no answer, Echo says so.
3. Keep past decisions and show how new information extends or challenges them. Only a person can mark a decision superseded.
4. When new content arrives, surface forgotten fixes or decisions automatically.
5. Show an **applicability check** for each match: what still holds, what changed, what is unknown, and what to check next.

Example: in April the team rejected MongoDB because billing needed joins and transactions. In December an update says
those needs changed. Echo brings back the original reasoning with its evidence and flags it for review. It does not treat
the old decision as permanently right, or as automatically replaced.

## Stack

| Part | Choice |
|---|---|
| Interface | Static HTML, CSS and JavaScript in [ui-ux/prototype/](ui-ux/prototype/). Served by `ui-ux/tools/serve.py` at http://127.0.0.1:5500 it shows live data from the API; opened as a file or as the hosted preview it uses mock data |
| Backend | FastAPI (Python 3.12). It also serves the website, so one Render web service is the whole product: [render.yaml](render.yaml), [docs/DEPLOY.md](docs/DEPLOY.md) |
| Memory | Supabase Postgres with full-text and trigram search |
| AI | [Adaption](https://adaptionlabs.ai) through an inference stack in the team's account, charged to the team's credits |

Adaption has no embeddings endpoint, so search uses Postgres full-text search instead of vectors.
All data is synthetic (the fictional company Kestrel Labs). API keys stay in `backend/.env`, which git ignores.

## Before submission

- The brief does not include the event Code of Conduct or any AI-tool rules. Check both before submitting.
- AI tools used so far: OpenAI Codex (plan review), Claude Code (planning, UI prototype, backend), Adaption (the product's AI calls).
