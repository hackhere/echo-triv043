# Deploying Echo (Render, free tier)

One Render web service runs everything: the FastAPI app serves the API under `/api` and the website at `/`.
The page finds the API at its own address, so there is no second service and no CORS setup.
The database stays on Supabase, and the AI calls go to Adaption.

```
Browser ──► Render web service (FastAPI)  ──►  Supabase Postgres (memory)
            ├─ /        the website            └► Adaption (extraction, answers, Echo checks)
            └─ /api/*   the API
```

## What you need

- The repository on GitHub. It can be private, because Render connects to private repositories.
- A free Render account (render.com, sign in with GitHub).
- Three values from your own `backend/.env`, typed into Render, never into the repository:
  - `ADAPTION_API_KEY`
  - `DATABASE_URL` (Supabase Session pooler URI)
  - `WRITER_PASSCODE`

## Steps (about 10 minutes)

1. Push the repository to GitHub.
2. In Render, choose **New → Blueprint** and pick the repository. Render reads [`render.yaml`](../render.yaml) and shows one web service, `echo-triv043`.
3. Fill in the three secret values when Render asks, then choose **Apply**. The first build takes 3–5 minutes.
4. Open `https://echo-triv043.onrender.com` (Render shows the exact address). The top bar should say **API OK · DB OK · LIVE**.
5. Check the whole demo story against the deployed copy (about 0.01 credits):

   ```bat
   cd /d d:\TRIV043\backend
   .venv\Scripts\python scripts\api_check.py --base https://echo-triv043.onrender.com
   ```

The deployed app uses the same Supabase database as your laptop, so the seeded Kestrel Labs memory is already there. There is no need to seed again.

## Things to know

- **The free tier sleeps.** After 15 minutes without visits the service stops, and the next visit takes about a minute while it wakes up. Before a demo, open the site a few minutes early. Optionally, a free uptime monitor (for example UptimeRobot) can call `/api/health` every 10 minutes to keep it awake.
- **Updates deploy automatically.** Every push to the main branch rebuilds and redeploys the service.
- **Writing needs writer mode.** Anyone with the link can read and ask. Upload, delete, review, Draft Check and mailbox sync need writer mode: the writer passcode, or a team invite link.
- **Team invite links** (`/#join=<key>`) switch writer mode on in one click. A writer copies one from the Writer mode button. By default the key is derived from `WRITER_PASSCODE`, so it needs no setup. Set `TEAM_INVITE_KEY` to your own value to cancel old links without changing the passcode, or to `off` to disable links.
- **Spending is capped.** AI calls stop once the logged spend reaches `ADAPTION_BUDGET_CREDITS` (25 by default).
- **Rate limits apply per visitor:** 20 questions a minute, plus upload and passcode limits.
- **The schema is applied at start-up** (`db/schema.sql`, written to be safe to run again), so a new database needs no manual step.
- **Mailbox connector:** leave the `IMAP_*` variables unset on Render unless you point it at a test mailbox.

## Reliability and scaling (for the architecture write-up)

- **No state on the server.** Memory lives in Postgres, so a restart or redeploy loses nothing, and several instances could run side by side.
- **Uploads run inside the request** (about 15–25 s, with a 180 s UI timeout). At larger scale, extraction and Echo checks would move to a background worker with a queue.
- **Search is Postgres full-text plus trigram search**, with no separate vector database. It is fine for thousands of documents. The Ask "memory overview" lists only the newest 40 documents.
- **Costs at demo size:**
  - Render free tier and Supabase free tier cost nothing.
  - Adaption costs about 0.0008 credits per question and 0.0007 per upload. The whole project has used about 0.4 credits.
