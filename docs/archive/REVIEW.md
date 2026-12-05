# Review of the original Echo plan

Reviewed on 5 December 2026 against all three pages of `PROJECT ECHO.pdf`.
The available build time is **15 hours**. This pass changes documentation only.
The original README is preserved, byte for byte, in [PLAN-v1.md](PLAN-v1.md).

## Recommendation

Keep **proactive rediscovery of organizational knowledge** as the main feature.
Add one small but useful improvement: **check whether the old knowledge still applies**.
Build cited Q&A, document management, and a simple history view around that feature.
Do not spend the limited time on graph rendering, analytics dashboards, or external integrations.

Proposed pitch:

> Echo finds the decision or fix your team forgot, shows why it matters now,
> and identifies what to verify before reusing it.

This is a proposed differentiation for this prototype, not a claim that no existing product does it.
Avoid broad claims that NotebookLM or Copilot can only do one kind of retrieval; the demo should establish Echo's value directly.

## What the original plan gets right

- The cross-project forgotten-fix scenario closely matches the brief's section 4.1.
- Extraction, retrieval, follow-up rewriting and alert verification give GenAI useful roles.
- The fictional Kestrel Labs dataset makes a reproducible, privacy-conscious demonstration possible.
- PostgreSQL plus pgvector can store documents, relationships and retrieval indexes without a separate graph database.
- Evidence panels and a human decision-review step are appropriate foundations.

## Changes needed before implementation

| Finding in v1 | Why it matters | Revision |
|---|---|---|
| Basic history and memory evolution are effectively in SHOULD | Section 3.3 requires preserving history, linking documents and demonstrating updates | Put a simple decision history and related-source links in the baseline; keep elaborate graph UI optional |
| Evaluation is SHOULD | Section 5.1 explicitly requires evaluation | Reserve build time for evaluation and report actual results before submission |
| Both frontend and backend cloud deployments are treated as mandatory | The PDF requires at least one functional cloud component | Prefer one cloud app deployment plus persistent database; prove upload and retrieval on the hosted URL |
| A 24-hour, four-person schedule | User has 15 hours; teammate count is unconfirmed | Use gated milestones; specify a simpler solo route from the start |
| Citation validation only checks that IDs exist | A real citation can still fail to support the sentence attached to it | Return claims with evidence spans; validate spans; assess support; remove unsupported claims or abstain |
| Invalid citations are dropped while answer text survives | This can leave a convincing unsupported assertion | Reject or regenerate affected claims once; fall back to source excerpts or an explicit insufficient-evidence answer |
| Gemini embeddings have a fastembed backup | Different embedding models produce incompatible vector spaces, even at the same dimension | Use one versioned embedding configuration; retry or use labelled lexical-only retrieval during outages |
| A new contradictory document can supersede an old decision | A stale sales note is newer than the actual launch decision | Compare scope, effective date and source authority; require an authorized human to confirm any change |
| A similar timeout is described as the exact same problem | Shared symptoms do not establish a shared root cause | Show a potentially relevant fix and the diagnostic evidence still needed |
| A lesson is treated like an active policy | Recommendations, approved decisions and reported facts have different authority | Preserve item type and approval state; label a lesson disagreement as a tension, not automatically a policy conflict |
| A single arbitrary similarity/confidence threshold | Similarity and model self-ratings are not calibrated probabilities | Retrieve candidates, verify evidence and tune on development cases; show evidence-based labels |
| One extraction call per document, without size limits | Long documents can overflow context or produce incomplete extraction | Bound input size; use section extraction for longer supported content; surface failures instead of silent truncation |
| Automatic alias merging | Two people can share a name or initials | Merge exact normalized identities only; leave uncertain aliases unresolved |
| Logging every question and answer; an ephemeral draft check | Drafts can leak into logs, caches or provider retention | Avoid app persistence for Check; disclose provider processing; minimize logs and define deletion |
| Cost supposedly grows with documents, not questions | Query embeddings and uncached answer generation also consume resources | Record ingestion and query costs separately, including retries and verification |
| Demo says Atlas is launching on September 30 | Demo takes place in December after the launch retro | Answer that Atlas launched on September 30; distinguish old targets from completed events |
| Evaluation count and alert ground truth are inconsistent | 12 + 6 + 5 is 23 questions, and one live trigger is actually an ephemeral Check | Define an exact evaluation manifest with separate QA, ingest-alert and draft-check cases |

## The new feature: applicability-aware rediscovery

Each Echo result answers four questions:

1. **What did we already know?** The prior decision or fix, with an original-source excerpt.
2. **Why might it help?** Concrete overlaps with the new input, with evidence from both sides.
3. **What changed or remains unknown?** Compare only stated constraints; absence of evidence is an unknown.
4. **What should we verify next?** A proposed diagnostic or review step, clearly separate from historical fact.

Example: April's event-store decision chose PostgreSQL because billing joins and transactions were required.
A December proposal for the **same event store** says a completed migration removed those requirements.
Echo should retrieve the April decision and surface changed assumptions, then ask for review.
It should not conclude that MongoDB is now the right choice or change the decision automatically.

Counterexample: if the December proposal concerns a separate experimental analytics store, that is a different scope.
The old decision can be useful context without being a contradiction.

For a bug report saying only "too many connections", Echo can point to the earlier connection-leak incident.
It must also state that the current root cause is unconfirmed and suggest checking pool metrics and session cleanup.

Implement this inside the existing alert-verifier response. It does not require another agent, a graph database,
a separate model call per assumption, or a new page.

## Optional additions after submission

- A review queue for decisions whose recorded assumptions have changed.
- An evidence trail of alerts marked useful, dismissed or reused. Measure actual feedback; do not invent money or time saved.
- Graph exploration, recurring-issue analytics and permission-aware personalization.
- Additional language support, OCR, live Slack/email ingestion and role-specific briefings after the core has been evaluated.

## Provider checks

These checks inform the plan; account quotas and available models must still be confirmed at build start.

- Gemini offers free-tier options, with data-use differences between free and paid tiers. Use synthetic demo data and review the selected tier's terms. [Official pricing](https://ai.google.dev/gemini-api/docs/pricing/)
- Embedding configuration includes model, dimensions and input format. Current Gemini models have different batching and retrieval-format behavior; pin the configuration and test one vector per chunk. [Official embeddings documentation](https://ai.google.dev/gemini-api/docs/embeddings)
- Groq exposes account-specific rate limits; strict structured output is model-dependent. Add a tested generation fallback only after the primary path works. [Rate limits](https://console.groq.com/docs/rate-limits), [structured outputs](https://console.groq.com/docs/structured-outputs)
- Render free web services sleep after 15 minutes without inbound traffic and have ephemeral local storage. Persist organizational memory in the database. [Render free services](https://render.com/docs/free)
- Supabase free projects can pause after low activity over seven days. Check the project before the demo. [Supabase pausing](https://supabase.com/docs/guides/platform/free-project-pausing)
- The original Hugging Face warning is substantially supported by the current documentation: CPU Basic has no hourly cost, but creating a compute-backed Space requires an eligible paid plan; Static Spaces remain free. [Spaces overview](https://huggingface.co/docs/hub/en/spaces-overview)

The plan targets free quotas for the synthetic demo. It does not promise guaranteed availability, account eligibility,
no-card registration across every provider, or a zero-cost production deployment.
