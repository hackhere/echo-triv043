-- B1 · Echo database schema (Postgres 15+ / Supabase). Safe to run again: every statement is idempotent.
--
-- Everything lives in its own schema, "echo". Supabase's public Data API only exposes the "public"
-- schema, so these tables cannot be read with the project's public (anon) key. The backend connects
-- as the database owner through the session pooler and is the only client.
--
-- No embeddings: search uses full-text (tsvector + GIN) and trigram similarity (pg_trgm).
-- Columns follow contract/types.ts. IDs are text: readable for fixtures ("D04", "L1"), otherwise
-- prefixed random ids (doc_, ch_, it_, lk_, al_, run_).

do $$
begin
  if exists (select 1 from pg_namespace where nspname = 'extensions') then
    create extension if not exists pg_trgm with schema extensions;
  else
    create extension if not exists pg_trgm;
  end if;
end $$;

create schema if not exists echo;
set search_path = echo, public, extensions;

do $$
begin
  if exists (select 1 from pg_roles where rolname = 'anon') then
    execute 'revoke all on schema echo from anon, authenticated';
  end if;
end $$;

-- ---------------------------------------------------------------- documents
create table if not exists echo.documents (
  id               text primary key,
  title            text not null,
  source_type      text not null check (source_type in ('meeting','email','report','ticket','postmortem','adr','note','other')),
  project          text not null,
  source_date      date,
  ingested_at      timestamptz not null default now(),
  content_hash     text not null unique,          -- sha256 of the cleaned text: duplicate check (409)
  source_text      text not null,                  -- every offset in chunks/items/alerts points into this
  page_starts      int[] not null default '{}',    -- PDF page start offsets, for "p.N" locators
  summary          text,
  status           text not null default 'processing' check (status in ('processing','ready','failed')),
  discovery_status text not null default 'skipped' check (discovery_status in ('done','failed','skipped')),
  error            text,
  warnings         text[] not null default '{}',
  timings_ms       jsonb
);
create index if not exists documents_source_date on echo.documents (source_date desc nulls last);

-- ---------------------------------------------------------------- chunks (search units for Ask)
create table if not exists echo.chunks (
  id           text primary key,
  document_id  text not null references echo.documents(id) on delete cascade,
  ordinal      int not null,
  text         text not null,
  -- The document's title and project, searched together with the chunk: a "Fix" section that never
  -- names its service or incident is still found by a question that does.
  context      text not null default '',
  locator      text,
  start_offset int not null,
  end_offset   int not null,
  search_text  text generated always as (context || ' ' || text) stored,
  tsv          tsvector generated always as (to_tsvector('english', context || ' ' || text)) stored,
  unique (document_id, ordinal),
  check (start_offset >= 0 and end_offset > start_offset)
);
-- Upgrade a database created before chunks.context existed: fill it from each chunk's document and
-- rebuild the search columns. The trigram index moves from text to search_text (recreated below).
do $$
begin
  if not exists (select 1 from information_schema.columns
                  where table_schema = 'echo' and table_name = 'chunks' and column_name = 'context') then
    drop index if exists echo.chunks_trgm;
    alter table echo.chunks drop column if exists tsv;
    alter table echo.chunks add column context text not null default '';
    update echo.chunks c set context = d.title || ' ' || d.project from echo.documents d where d.id = c.document_id;
    alter table echo.chunks
      add column search_text text generated always as (context || ' ' || text) stored,
      add column tsv tsvector generated always as (to_tsvector('english', context || ' ' || text)) stored;
  end if;
end $$;
create index if not exists chunks_document on echo.chunks (document_id);
create index if not exists chunks_tsv on echo.chunks using gin (tsv);
create index if not exists chunks_trgm on echo.chunks using gin (search_text gin_trgm_ops);

-- ---------------------------------------------------------------- items (extracted knowledge)
create table if not exists echo.items (
  id             text primary key,
  document_id    text not null references echo.documents(id) on delete cascade,
  chunk_id       text references echo.chunks(id) on delete set null,
  ordinal        int not null,
  type           text not null check (type in ('decision','discussion','issue','solution','event','project_update','lesson','action')),
  topic_key      text,
  scope          text,
  title          text not null,
  statement      text not null,
  rationale      text,
  alternatives   jsonb not null default '[]',      -- [{option, why_rejected}]
  assumptions    jsonb not null default '[]',      -- ["..."]
  people         text[] not null default '{}',
  effective_date date,
  approval_state text not null default 'unknown' check (approval_state in ('proposed','approved','completed','recommendation','reported','unknown')),
  memory_state   text not null default 'none' check (memory_state in ('current','superseded','pending_review','none')),
  quote_text     text not null,                    -- verified to exist in documents.source_text
  quote_start    int not null,
  quote_end      int not null,
  quote_locator  text,
  keywords       text not null default '',          -- model-suggested search words ("connection leak; PgBouncer")
  search_text    text generated always as (title || ' ' || statement || ' ' || coalesce(scope, '') || ' ' || coalesce(rationale, '') || ' ' || keywords) stored,
  tsv            tsvector generated always as (to_tsvector('english', title || ' ' || statement || ' ' || coalesce(scope, '') || ' ' || coalesce(rationale, '') || ' ' || keywords)) stored,
  unique (document_id, ordinal),
  check (quote_start >= 0 and quote_end > quote_start)
);
-- Upgrade a database created before items.keywords existed: the two generated search columns are
-- rebuilt to include it (their indexes are recreated just below). Items stored earlier keep ''.
do $$
begin
  if not exists (select 1 from information_schema.columns
                  where table_schema = 'echo' and table_name = 'items' and column_name = 'keywords') then
    alter table echo.items drop column if exists search_text, drop column if exists tsv;
    alter table echo.items add column keywords text not null default '';
    alter table echo.items
      add column search_text text generated always as (title || ' ' || statement || ' ' || coalesce(scope, '') || ' ' || coalesce(rationale, '') || ' ' || keywords) stored,
      add column tsv tsvector generated always as (to_tsvector('english', title || ' ' || statement || ' ' || coalesce(scope, '') || ' ' || coalesce(rationale, '') || ' ' || keywords)) stored;
  end if;
end $$;
create index if not exists items_document on echo.items (document_id);
create index if not exists items_topic on echo.items (topic_key);
create index if not exists items_tsv on echo.items using gin (tsv);
create index if not exists items_trgm on echo.items using gin (search_text gin_trgm_ops);

-- ---------------------------------------------------------------- links (item-to-item relations and reviews)
-- "src <relation> dst": src supersedes dst, src resolves dst, ...
-- Only a link with relation 'supersedes' and review_state 'confirmed' makes dst superseded.
create table if not exists echo.links (
  id             text primary key,
  src_item_id    text not null references echo.items(id) on delete cascade,
  dst_item_id    text not null references echo.items(id) on delete cascade,
  relation       text not null check (relation in ('resolves','revises','supersedes','related','possible_conflict')),
  explanation    text,
  review_state   text not null default 'auto' check (review_state in ('auto','pending','confirmed','dismissed')),
  reviewer       text,
  reviewed_at    timestamptz,
  effective_date date,
  reason         text,
  created_at     timestamptz not null default now(),
  unique (src_item_id, dst_item_id, relation),
  check (src_item_id <> dst_item_id)
);
create index if not exists links_dst on echo.links (dst_item_id);
create index if not exists links_pending on echo.links (review_state) where review_state = 'pending';

-- ---------------------------------------------------------------- alerts (Echo results for stored documents)
create table if not exists echo.alerts (
  id                    text primary key,
  trigger_document_id   text not null references echo.documents(id) on delete cascade,
  trigger_item_id       text references echo.items(id) on delete cascade,
  prior_item_id         text not null references echo.items(id) on delete cascade,
  kind                  text not null check (kind in ('potential_solution','prior_decision','possible_conflict','related_lesson')),
  strength              text not null check (strength in ('strong','needs_review')),
  scope_match           text not null check (scope_match in ('same','different','unclear')),
  why_relevant          text not null,
  trigger_quote_text    text not null,
  trigger_quote_start   int,
  trigger_quote_end     int,
  trigger_quote_locator text,
  assumptions           jsonb not null default '[]',   -- [{assumption, status, evidence}]
  next_check            text not null,
  review_status         text not null default 'new' check (review_status in ('new','useful','dismissed')),
  review_link_id        text references echo.links(id) on delete set null,
  created_at            timestamptz not null default now(),
  unique (trigger_item_id, prior_item_id)
);
create index if not exists alerts_created on echo.alerts (created_at desc);
create index if not exists alerts_trigger_document on echo.alerts (trigger_document_id);

-- ---------------------------------------------------------------- query_runs (each Ask; Draft Check is never stored)
create table if not exists echo.query_runs (
  id                  text primary key,
  question            text not null,
  standalone_question text,
  status              text not null check (status in ('answered','partial','not_found','conflicting')),
  claims              jsonb not null default '[]',
  source_document_ids text[] not null default '{}',
  latency_ms          int,
  created_at          timestamptz not null default now()
);

-- ---------------------------------------------------------------- gaps (questions memory could not answer)
create table if not exists echo.gaps (
  question_key  text primary key,                   -- normalized question
  question      text not null,
  count         int not null default 1,
  last_asked_at timestamptz not null default now()
);

-- ---------------------------------------------------------------- llm_calls (every Adaption call: tokens and cost)
-- No foreign keys on purpose: the spending log survives document deletes.
create table if not exists echo.llm_calls (
  id             bigint generated always as identity primary key,
  created_at     timestamptz not null default now(),
  task           text not null,                     -- extract, rewrite, answer, verify, check, health
  model          text not null,                     -- what we asked for, e.g. stack/glm-5-3-flash-1
  response_model text,                              -- what Adaption reports it ran
  input_tokens   int,
  output_tokens  int,
  cost           numeric(14, 8),                    -- as reported by Adaption
  latency_ms     int,
  ok             boolean not null,
  error          text,
  document_id    text,
  run_id         text
);
create index if not exists llm_calls_created on echo.llm_calls (created_at desc);
