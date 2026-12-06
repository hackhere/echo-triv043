# Echo backend

FastAPI service behind the Echo UI. It stores documents and extracts decisions, issues and lessons from them. It answers questions with quoted evidence and raises Echo alerts when new knowledge matches something already in memory.

**Every AI call goes to Adaption (adaptionlabs.ai) and is charged to the team's Adaption account.**

Response shapes follow [docs/API-CONTRACT.md](../docs/API-CONTRACT.md) and [contract/examples/](../contract/examples/), which the UI prototype already renders.

## Modules

Built in this order. Status is updated as each one lands.

| # | Module | Files | Delivers | Done when | Needs from you | Status |
|---|---|---|---|---|---|---|
| B1 | Foundation | `core/config.py` `core/db.py` `db/schema.sql` `app/main.py` `app/errors.py` `app/deps.py` | Settings, database tables, app with CORS, the error format, writer passcode, rate limit, `/api/health` | `/api/health` returns `db: ok` | Supabase connection string, a writer passcode | **built** (health returns db: ok) |
| B2 | Adaption gateway | `core/llm.py` | One function for every model call: JSON output, validation, retries, timeouts, and a usage and cost log | A test call through your stack returns valid JSON and is logged | Adaption API key and stack name | **built** (live JSON call via your stack, logged with cost) |
| B3 | Text pipeline | `core/parse.py` `core/chunk.py` `core/quotes.py` | PDF/TXT/MD/paste → text, within limits. Chunks with character offsets. An exact-quote finder | Unit tests pass | Nothing | **built** (tests pass) |
| B4 | Ingestion | `core/extract.py` `core/ingest.py` | One model call per document → items with verified quotes. Duplicate check. Atomic save | Uploading D04 gives one decision item whose quote highlights in the source | Nothing (uses B1, B2) | **built** (D04 → 1 decision, quote 417–510 under "Decision", as in the contract example) |
| B5 | Search | `core/search.py` | Postgres full-text and trigram search over chunks and items, merged by rank fusion. Each chunk is searched with its document's title and project | Each factual eval question finds its source in the top 5 | Nothing | **built** (measured in B12) |
| B6 | Ask | `core/answer.py` | Follow-up rewrite, a memory overview for broad questions (projects, people, meetings, what memory holds), grounded claims with quotes, unsupported claims dropped, "Not found in memory", gaps log | Real answers match the `ask.answered` / `ask.not_found` shapes | Nothing | **built** (see "Ask" below) |
| B7 | Echo discovery | `core/discover.py` | Candidates → one batched check → alerts with the four-part card. Conflicts go to review. Draft Check | Uploading L1 raises the alert pointing to D02 | Nothing | **built** (verifier bench: 26 of 27 runs right; see "Models" below) |
| B8 | Memory and reviews | `core/memory.py` | Topic timelines, review actions (confirm / keep / not related), stats, gaps | Confirming D06 → D05 marks D05 superseded | Nothing | **built** (the seed confirms it) |
| B9 | API routes | `app/schemas.py` `app/routers/*.py` | The 17 endpoints in the contract, with Pydantic schemas | `/docs` lists all 17 and each returns the contract shape | Nothing | **built** (every response is checked against `app/schemas.py`; the contract examples pass) |
| B10 | Demo data and seed | `../data/` `scripts/seed.py` | Kestrel Labs texts (D01–D10, L1, L2, C1, C2, E1). The seed runs the real pipeline in date order | A fresh database seeds with no errors | Nothing | **built** (`python scripts\seed.py --reset`) |
| B11 | Deploy and connect UI | `render.yaml` `../ui-ux/prototype/js/` | Backend on Render. The UI switches from mock data to the live API | The hosted UI runs the whole demo | GitHub repo, Render account | **ready to deploy**: the API also serves the website at `/` (one service), `render.yaml` and [docs/DEPLOY.md](../docs/DEPLOY.md). Verified locally with the same start command; waiting for the GitHub repo and Render account |
| B12 | Evaluation | `../eval/` | 24 test cases, a runner and a results table | `eval/results.md` is filled in from a real run | Nothing | **built**: 33 cases. First run (24 cases): 23/24, the F3 search miss (kept in `eval/results-run1.md`). After the fixes: 33/33, citations 79/79, abstention 6/6, recall@5 17/17. First run with full-text Ask: 32/33, the F4 quote-marker failure (kept in `eval/results-run2.md`). After that fix: 33/33 again, 0/21 wrongly refused (`eval/results.md`) |

B3 and B10 need nothing from you and can start straight away.

## Models (measured, not guessed)

`scripts\bakeoff_extract.py` runs the real extraction prompt on demo documents with several Adaption models. On D01 + D02:

| Model | Time | Cost (credits) | Quotes verified |
|---|---|---|---|
| glm-5.3-flash | 180 s + 166 s | 0.021 | 15/15 |
| glm-5.2 | 76 s + 65 s | 0.036 | 11/13 |
| qwen3.8-27b | 24 s + 41 s | 0.010 | 11/14 |
| **gemma-4-31b-it** | **15 s + 10 s** | **0.001** | 8/10, then 10/10 once quotes may span bullet points |
| deepseek-v4-flash | 100 s + 124 s | 0.005 | 10/10 |

Uploads run inside the request (90 s client timeout), so Echo uses the **`stack/echo-fast`** stack (gemma-4-31b-it, tools off), created in the team's Adaption account. `ADAPTION_MODEL_<TASK>` can route one task elsewhere.

The Echo check (discovery) was measured the same way: the verify step run 3 times on each of 9 fixed cases (L1 → the D02 fix; L2 → a review of ADR-007; Draft Checks C1 and C2; D02, D03 and D08 replayed as they ran in the seed, seeing only older documents; D09 and D10 must stay quiet). The script is a development tool and is not in the repo; `eval/run_eval.py` covers the same stories end to end.

| Verifier | Passed | Time per check | Cost per check |
|---|---|---|---|
| **gemma-4-31b-it** (`echo-fast`), final prompt and search | **26/27** (once, D03 got a weak "related lesson" link to D02) | 1–6 s (C1 once 13 s) | ~0.0003 |
| gemma-4-31b-it, before the fixes below | L1 0/4 | 2–7 s | ~0.0003 |
| qwen3.5-397b (`echo-smart`) | not usable here | 55–85 s, hit the 6,000-token limit | ~0.022 |

What fixed L1 (a Comet ticket whose fix sits in a Beacon post-mortem):
- **Keywords.** Extraction also writes 3–8 search phrases per item, part of the search vector (`items.keywords`). A symptom ("too many connections") now meets the words of its fix ("connection leak", "pool exhaustion"), which lexical search could not do alone. Before, the D02 fix was never among the candidates.
- **Scope for fixes means the same failure mechanism**, so a fix from another project can be a strong match; scope for decisions still means the same system, project and use.
- **Topic keys come with their project and scope** in the prompt, so a ticket that merely mentions PostgreSQL no longer joins the event-store database history.
- Explanations never show the prompt's N1/C1 labels (rule in the prompt, plus a scrub in code).
- Two rules are enforced in code, not left to the model: a "potential solution" is only offered for a new *issue*, and it must point at a solution, lesson or decision, never at another issue. Before this, a database-choice discussion got a connection-pool fix as its "solution" because both mention PostgreSQL.
- When a new item disagrees with a fact held by a current decision and by later reports, the prompt asks for the current decision: that is the one a person must review (D08's "15 August" → D06, not the D07 retrospective).

## Ask

- **The model reads all of memory.** While the documents add up to at most 120,000 characters (`FULL_MEMORY_CHARS`, about 30,000 tokens), each question is answered from the full text of every document (the newest 40), with its summary and recorded items. The search passages are left out then, because they would only repeat that text. The demo memory is 12,600 characters. Above the limit, Ask falls back to the search passages plus each document's opening lines.
- **A plain answer first, evidence underneath.** The model returns `answer` (1 to 4 plain sentences) and the `claims` it rests on. The chat shows the answer, then a source list, with the quoted points one click away. `answer` itself is not quote-checked; it is written from the same model output as the checked claims, and it is dropped whenever no claim survives the check.
- **Specific and broad questions** both work: "Why did we choose PostgreSQL?", "What meetings do we have notes from?", "Give me an overview of the Atlas project", "Who is Priya Raman?". Each document's items are shown with their quote and memory status (current, superseded and by what, pending review).
- **Adding files from the chat.** Attach a file with the paperclip, or drop it on the message box. Without writer mode the chat asks for the passcode first (`POST /api/auth/check`; the passcode stays in the tab's memory, never in the thread or storage). Then it suggests a title, type and project, and uploads through `POST /api/documents` or `/api/connectors/import`. A question sent with the file is answered once the file is in memory. "Turn on writer mode" and "turn off writer mode" also work as chat messages.
- **Ask from any page.** An "Ask Echo" button (or the `/` key) opens the same chat in a side panel on the Library, Echo and document pages. The conversation is shared with the Ask page. On a document page, a question that says "this", "it" or "document" gets a short note in `history` naming that document, so the rewrite step turns "Summarize this document" into a question about it; no API change. In the panel, a source tag opens its document at the quote.
- **The evidence rule is unchanged.** Every claim needs a quote that is checked character for character against the source. Summaries are shown to the model but can never be quoted. A question about something memory does not hold still gets "Not found in memory" (eval cases N1–N6).
- **Each chunk is searched with its document's title and project** (`chunks.context`). In the first full eval run, "How was the Beacon checkout outage fixed?" missed the post-mortem's "Fix" section, because that section never says "Beacon" or "checkout".
- **Quote markers.** The model sometimes copies the `<<<` `>>>` markers that frame source text into a quote. They are removed from the ends of a quote before the exact-match check, which is otherwise unchanged (eval case F4, `eval/results-run2.md`).
- **Cost.** About 8,300 input tokens per question at demo size, close to the earlier overview prompt (7,200), because the duplicate search passages are left out (measured: Ask p50 5.2 s, p95 10.4 s, 0.0008 credits per question). Loading the sources takes one database round trip.
- **Known limit.** Full reading stops at 120,000 characters of text (about 30,000 tokens per question), and Ask then falls back to search plus opening lines. Even that overview grows with memory: at 40 documents with about 6 items each it would be about 20,000 tokens. Past demo size it should keep item quotes only for the documents search found.

## Connectors (email and meetings)

`core/connectors.py`, `app/routers/connectors.py`. A connector turns a message or transcript into text plus a title, type and date, then sends it through the normal upload pipeline. Connected content is extracted, quoted, searched and checked by Echo like any upload, and the same content twice is refused as a duplicate.

| Connector | How | Status |
|---|---|---|
| Email files (.eml) | Upload in the Library (the file tab takes .eml) or `POST /api/connectors/import`. Subject → title, Date → source date, From/To/Cc kept, quoted replies dropped, HTML mail turned into text | built |
| Meeting transcripts (.vtt, .srt) | Same upload. Timestamps and cue numbers removed, lines become "Speaker: text", a date in the file name becomes the source date | built |
| Mailbox (IMAP) | `IMAP_HOST`, `IMAP_USER`, `IMAP_PASSWORD`, `IMAP_FOLDER` in `.env`, then "Sync mailbox" in the Library or `POST /api/connectors/imap/sync`. Reads the newest 5 messages of one folder without changing the mailbox | built, off until configured |
| Gmail, Outlook, Slack, Drive (live) | Each needs an OAuth app registration, stored tokens and a sync job | planned (listed in `GET /api/connectors`) |

Demo files (fictional) are in `data/connectors/`:
- **The Ledger email** raises the Beacon fix (D02) as a potential solution and a related lesson. This is the brief's forgotten-knowledge story, arriving by email.
- **The Atlas transcript** links back to the May decision (D05) to keep offline mode out of the launch.

Use only a test mailbox with made-up emails: whatever is imported is sent to Adaption and stored in Supabase.

## Scripts

| Script | What it does | Credits |
|---|---|---|
| `scripts\check_setup.py` | Settings, database, stacks, one tiny call | ~0 |
| `scripts\seed.py --reset` | Loads D01–D10 in date order through the real pipeline, confirms D06 → D05 | ~0.03 |
| `scripts\ingest_file.py L1` | Uploads one demo file and prints items, quotes, alerts and cost | ~0.003 |
| `scripts\bakeoff_extract.py D01 D02` | Compares models on extraction | ~0.1 |
| `scripts\api_check.py` | Runs the demo story against the running API: Ask, uploads L1 and L2, Draft Check C1 and C2, then deletes L1 and L2 again (`--keep` leaves them; `--base <url>` checks Render) | ~0.01 |
| `scripts\llm_smoke.py` | One tiny call plus one JSON call | ~0.001 |

## How Adaption is used

- **One door.** Only `core/llm.py` talks to Adaption, so every call is in one place and logged.
- **Through your inference stack.** With `ADAPTION_MODEL=stack/<name>` (ours: `stack/echo-fast`), every call runs through the inference stack you created in the Adaption app. Stacks can be created in the app or through the API (`echo-fast` and `echo-smart` were created through the API).
- **Your credits.** The API key is made inside your Adaption account. Every call made with it is charged to your organization's credits. Each response also reports its token usage and cost, and we save that in the `llm_calls` table so we can show what Echo spent.
- **Search without embeddings.** Adaption has no embeddings endpoint, so search uses Postgres full-text and trigram search, helped by the model-written keywords on each item. At hackathon scale (tens of documents), the model's verification step does the fine-grained matching.
- **Rate limit.** Adaption answers 429 "retry after 60 seconds" when one user fires many calls at once (we hit it with 9 parallel calls during a benchmark). Echo makes its calls one after another per request, and a 429 becomes `503 provider_busy` with `retry_after_s`.
- **Database round trips.** The Supabase database is in Tokyo, about 200–260 ms per round trip. Connections run in autocommit mode so a read is one round trip (it used to be BEGIN + query + COMMIT, ~930 ms), each search returns its rows in the same query, and discovery searches up to 3 new items at once.

## Setup (Windows cmd)

```bat
cd /d d:\TRIV043\backend
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
python scripts\check_setup.py
```

- Fill in `.env` yourself and save it. It is never committed.
- `check_setup.py` prints which settings are set (never their values), connects to Supabase, and lists your Adaption stacks with the exact name to put in `ADAPTION_MODEL`.
  - It then makes one tiny test call and prints its tokens and cost.
  - Add `--no-call` to skip the test call.
- Start the API with `uvicorn app.main:app --reload --port 8000` (in your own cmd window `--reload` restarts it when code changes; in a background shell without a console it can hang on restart, so leave it off there and restart by hand). The API docs are then at http://localhost:8000/docs.
- Open **http://127.0.0.1:8000**: the API serves the website too, already on live data. (`python ..\ui-ux\tools\serve.py` at http://127.0.0.1:5500 also still works.) Opening the HTML file directly shows mock data. The footer then shows "Live data" and what Echo has spent on Adaption.
- After changing prompts, `python scripts\seed.py --reset` rebuilds the demo memory and `python scripts\api_check.py` checks the demo story end to end.

## Rules the code follows

- Secrets live only in `backend/.env` (gitignored) and in Render's environment variables. They never go in code, logs or the UI.
- Upload, delete, review and Draft Check need writer mode: the writer passcode, or the team invite key from an invite link, in the `X-Writer-Passcode` header.
- Ask also reads the built-in Echo user guide (`core/guide.md`), so questions about the website itself are answered and quoted like any other. Keep the guide in step with the UI.
- Document text is untrusted. Instructions inside a document are ignored, and every quote is checked against the source before it is shown.
- The backend decides memory state. Uploading never changes a decision on its own; only a confirmed review does.
