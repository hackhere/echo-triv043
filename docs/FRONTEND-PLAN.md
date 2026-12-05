# Echo Frontend Plan

**Owner:** frontend developer · **Reviewer:** backend owner · **v1, 5 December 2026**

**Read first, about 10 minutes:**
- [FINAL-PLAN §0](FINAL-PLAN.md#0-what-we-are-building): what Echo is.
- [FINAL-PLAN §12](FINAL-PLAN.md#12-demo-script-4-minutes): the 4-minute demo. Every screen below exists to make that demo work.
- [API-CONTRACT.md](API-CONTRACT.md): every endpoint, type and behaviour rule.

**This plan is yours.** Change anything about *how* the UI is built. Changes to the **API contract** need the backend owner's agreement (see contract §7).

---

## 1. What the UI must make obvious

1. **Evidence is always one click away.** Every answer sentence and every Echo card shows its source, date and exact quote.
2. **Echo speaks up without being asked.** After an upload, matching past knowledge appears immediately as a card.
3. **History is visible.** Old decisions stay on screen as *superseded*, never deleted. Conflicts show as *pending review*, not as the new truth.
4. **Honest uncertainty.** Labels like "Needs review", "Unknown" and "Not found in memory" are shown clearly. There are **no percentages** anywhere.

## 2. Stack (suggested; switch if you're much faster with something else)

**Vite + React + TypeScript + Tailwind CSS + React Router + TanStack Query**, deployed on **Vercel**.

TanStack Query takes care of loading, error and retry states for every request. The contract doesn't depend on a framework, so Vue, Svelte or plain JS would also work.

## 3. Setup (first 45 minutes)

```
frontend/
├── src/
│   ├── api/        client.ts · types.ts (copy from contract §4) · mocks.ts · hooks.ts
│   ├── pages/      LibraryPage · DocumentPage · AskPage · EchoPage
│   ├── components/ (see §5)
│   └── App.tsx     router + shell
├── .env.local      VITE_API_BASE=http://localhost:8000   VITE_USE_MOCKS=true
└── vercel.json     (SPA rewrite to index.html)
```
- **`client.ts`:** a fetch wrapper that:
  - prepends `VITE_API_BASE`;
  - adds `X-Writer-Passcode` from writer-mode state when present;
  - aborts after 90 s;
  - parses `{ error }` bodies into a typed `ApiError`.
- **`mocks.ts`:** when `VITE_USE_MOCKS=true`, return files from `../contract/examples/` after a 600–1500 ms delay (map in contract §6).
  - Make mocks switchable **per endpoint** so you can move to the real API one endpoint at a time.
  - Add a debug toggle that returns `error.provider_busy.json` to test error states.
- **Deploy to Vercel at H1**, even if it's only the shell with mocks.
  - Set Vercel's root directory to `frontend/` and add the env var `VITE_API_BASE` = the backend Render URL.
  - Send the Vercel URL to the backend owner for CORS.

## 4. Screens

### App shell
- Header with the name **Echo**, nav (**Library · Ask · Echo**) and counters from `GET /api/stats` (e.g. *3 new alerts* on the Echo tab, *2 pending reviews*).
- **Writer mode** button:
  - Opens a dialog → `POST /api/auth/check` → keep the passcode in memory or `sessionStorage`.
  - Upload, delete, review, Draft Check and Useful/Dismiss are hidden or disabled without it.
- **Warm-up banner:**
  - On load, call `GET /api/health`.
  - If there's no answer within 3 s, show "Waking up the server (free hosting), up to a minute…".
  - Hide it once health returns OK.

### Library (`/library`)
- Table or cards of `DocumentSummary`: title, type badge, project, source date, status, item and alert counts. Filters for project and type (options from `stats`).
- **Upload panel** (writer only):
  - Two tabs, *Upload file* and *Paste text*.
  - Fields: title, source type, project, source date.
  - Submit → an indeterminate progress indicator: "Reading → extracting → checking memory (up to a minute)".
- **After upload:**
  - Show any returned `alerts` straight away in a highlighted "Echo found something" section. *This is the key moment in the demo.*
  - Show `warnings` if there are any.
  - If `discovery_status = "failed"`, show a "Retry Echo check" button.

### Document detail (`/library/:id`, or a side drawer)
- Summary, metadata and the **source viewer**: the full `source_text` with quotes highlighted (contract §5.5).
- **Extracted items**, one card each:
  - type badge, title, statement, rationale;
  - rejected alternatives and assumptions (as chips), people;
  - `memory_state` badge;
  - clicking the quote scrolls to its highlight.
- **Related:** links to other documents' items (relation + explanation).
- **Timeline:** for each item with a `topic_key`, a "View history" button opens `GET /api/topics/{topic_key}` in the Timeline component.
- Delete (writer only) with a confirmation dialog.

### Ask (`/ask`)
- Chat layout. User messages on the right; answers as **claim paragraphs**, each followed by source chips `[S1]`.
- Clicking a chip opens the **source drawer**: document title, type, date, `label` badge (current, superseded, …), the excerpt, the exact quote, and "Open full document".
- **Status badge on each answer:**
  - `answered`: no badge needed.
  - `partial`: amber badge, with `gaps` listed underneath.
  - `conflicting`: red-amber badge, showing both sides.
  - `not_found`: a calm grey "Not found in memory" card that shows `gaps`.
- **Follow-ups:** send the last ≤ 6 turns as `history` (contract §5.8). Add a "New conversation" button.
- **Suggested starter questions** (clickable): *Why did we choose PostgreSQL for tracking events?* · *When did Atlas launch?* · *What caused the March checkout timeouts?*
- Show a small "answered in 4.2 s" note from `latency_ms`.

### Echo (`/echo`)
- **Feed** of `AlertCard`s from `GET /api/alerts`, with filter tabs *New / Useful / Dismissed / All*. Useful/Dismiss → `PATCH`.
- **Draft Check** panel (writer only; SHOULD):
  - Textarea + project select → `POST /api/echo-check`.
  - Results use the same `AlertCard` without Useful/Dismiss, plus a note: "Not saved."
- **Pending reviews** section (`GET /api/reviews?state=pending`). Each row opens the **ReviewDialog**:
  - Old item and new item side by side, each with its quote.
  - Three buttons:
    - **Confirm replacement**: requires the effective date and a reason.
    - **Keep current decision.**
    - **Not related.**
  - Name field → `POST /api/reviews/{link_id}`.
  - Afterwards, refresh the topic timeline and stats.

## 5. Components

| Component | Notes |
|---|---|
| `AlertCard` | **The most important component** (layout below) |
| `ClaimList` + `SourceChip` | Claims with `[S#]` chips; a chip opens `SourceDrawer` |
| `SourceDrawer` / `SourceViewer` | Highlight by `start`/`end`, falling back to text search; scroll the highlight into view |
| `Timeline` | Vertical list, oldest → newest. Superseded entries are greyed with strikethrough on the statement; current entries are bold with a green mark; `pending_review` entries are amber with a "Review" button. Each entry shows its links. |
| `ReviewDialog` | Side-by-side items + three actions + reason/effective-date fields |
| `UploadPanel` | File or paste input + metadata + progress + post-upload alerts |
| `Badge` variants | `memory_state`, `label`, `strength`, `kind`, `source_type`, assumption `status` |
| `WriterModeDialog`, `WarmUpBanner`, `ErrorBanner`, `EmptyState`, `LoadingState` | Shared states (§6) |

**AlertCard layout:**
```
┌──────────────────────────────────────────────────────────────────┐
│ POTENTIAL SOLUTION · Strong            Comet  ←  Beacon (Mar 22)  │
│ Triggered by: Ticket COMET-212 · Nightly export jobs time out     │
├──────────────────────────────────────────────────────────────────┤
│ PAST KNOWLEDGE                                                    │
│ Close sessions in the retry wrapper and tune the pool             │
│ PM-2026-03 · postmortem · 22 Mar 2026                    [open ↗] │
│ "Root cause: the retry wrapper opened a new session on every…"    │
│                                                                   │
│ WHY IT'S RELEVANT NOW                                             │
│ Both reports describe jobs timing out while PostgreSQL reports…   │
│ New: "The logs show "too many connections" from PostgreSQL…"      │
│                                                                   │
│ STILL APPLIES?                                   Scope: same      │
│ ✓ Both systems use the shared PostgreSQL cluster                  │
│ ✓ Failures are retried automatically                              │
│ ? Comet's retry path leaks sessions the way Beacon's did          │
│                                                                   │
│ SUGGESTED CHECK (advice, not a fact)                              │
│ Watch open connections and pool usage during the export window…   │
├──────────────────────────────────────────────────────────────────┤
│ [Useful] [Dismiss]                              [Open review →]   │
└──────────────────────────────────────────────────────────────────┘
```
- Kind labels:
  - `potential_solution`: "Potential solution"
  - `prior_decision`: "Past decision"
  - `possible_conflict`: "Possible conflict"
  - `related_lesson`: "Related lesson"
- Assumption marks: ✓ still holds (green) · ⚠ changed (amber) · ? unknown (grey).
- "Open review" appears only when `review_link_id` is set.

## 6. States every screen needs

| State | What to show |
|---|---|
| Loading | Skeletons for lists; the progress text from §4 for upload, ask and check |
| Empty | Friendly text + next action ("No documents yet. Upload one or ask the admin to seed the demo") |
| Error | `error.message` + Retry. For `provider_busy` / `rate_limited`, a countdown from `retry_after_s`. For `unauthorized`, open the writer dialog. |
| Cold start | Warm-up banner (§4) |

## 7. Look and feel

- **Projector-friendly:** base font 16–18 px, high contrast, generous spacing. Test at 1280×720 and full-screen 1080p.
- **Colour meanings, used everywhere:**
  - green = current / still holds;
  - grey + strikethrough = superseded;
  - amber = pending review / changed / needs review;
  - red = conflicting (use sparingly).
  - Each colour always comes with a text label, never colour alone.
- Quotes in a monospace or serif block with a left border. Generated text in normal type. Users should always be able to tell a **source quote** from **AI wording**.
- Dates shown as `22 Mar 2026`.

## 8. Order of work (matches the FINAL-PLAN §10 gates; the 12-hour track is in brackets)

| By | Build with mocks | Switch to the real API when the backend says it's ready |
|---|---|---|
| **H1** [H1] | Shell, routing, `client.ts`, `mocks.ts`, writer dialog, warm-up banner; **deployed on Vercel** | `/health` |
| **H3** [H2.5] | Library list, upload panel, document detail + source viewer | `/documents` list/detail/upload/delete, `/stats` |
| **H5** [H4.5] | Ask: claims, chips, drawer, status badges, follow-ups | `/ask` |
| **H7.5** [H6.5] | `AlertCard`, Echo feed, post-upload alert section | `/alerts`, upload's `alerts` |
| **H9** [H8] | Timeline, ReviewDialog, Draft Check (if on schedule) | `/topics`, `/reviews`, `/echo-check` |
| **H10** [H8] | 🧊 **Feature freeze**: no new screens after this | |
| H10–13 | Polish, empty/error states, projector test, gap list tab (if built) | `/gaps` |
| H13–14 | Help record the backup demo video; slides | |

**Cut order if late:** gap list tab → Draft Check → ReviewDialog side-by-side styling (a simple list of 3 buttons is fine) → filters.
**Never cut:** the post-upload alert section, `AlertCard`, Ask with source chips, the Timeline.

## 9. Rules

- **Never** put the writer passcode, API keys or DB URLs in code, `.env` committed files or Vercel env vars. The only env var is `VITE_API_BASE`.
- Render all API strings as **text**. No `dangerouslySetInnerHTML`. Document text is untrusted.
- Don't compute or invent anything the API doesn't send: no confidence percentages, no "time saved", no made-up counts.
- Don't hard-code demo answers. In production builds (`VITE_USE_MOCKS=false`) every screen must show live data.

## 10. Working with the backend owner

- **Repo:** you own `frontend/`, and the backend owner owns `backend/`, `data/`, `eval/`. Pull `main` at least every hour.
- **Commits:** small and often, to `main` or short-lived branches. Don't edit the other person's folder; ask instead.
- **Contract:** `docs/API-CONTRACT.md` + `contract/examples/` change only by agreement (contract §7). Type mismatch? Check the backend's live `/docs` page and message the backend owner. Don't work around it silently.
- **Sync:** a 5-minute check at each gate (H1, H3, H5, H7.5, H9, H10). What's live, what's switched from mocks, what's blocking.
- **Ready signal:** the backend owner posts "✅ `/api/ask` live on Render". You flip that endpoint off mocks and test it within 15 minutes.
