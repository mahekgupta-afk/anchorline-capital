-- Anchorline Capital schema. Run once in the Supabase SQL editor.
create table if not exists positions (
  id bigserial primary key,
  ticker text not null,
  qty numeric not null,
  entry_date date not null,
  exit_by date not null,
  entry_price numeric,
  exit_price numeric,
  pnl numeric,
  status text not null default 'open' check (status in ('open','closed')),
  event_id text not null unique,          -- one trade per event
  source text not null,
  url text not null,
  headline text not null,
  reason text not null,                   -- written BEFORE the order
  confidence numeric,
  source_trust numeric,
  buy_client_order_id text unique,
  created_at timestamptz not null default now(),
  closed_at timestamptz
);
create table if not exists trades (
  id bigserial primary key,
  position_id bigint references positions(id),
  side text not null,
  ticker text not null,
  qty numeric not null,
  client_order_id text unique,
  alpaca_order_id text,
  status text,
  detail text,
  created_at timestamptz not null default now()
);
create table if not exists incidents (
  id bigserial primary key,
  kind text not null,
  detail text not null,
  created_at timestamptz not null default now()
);
create table if not exists rule_settings (
  version int primary key,
  settings jsonb not null,
  source_email text,
  created_at timestamptz not null default now()
);

-- Phase 2 additions -------------------------------------------------------
alter table positions drop constraint if exists positions_status_check;
alter table positions add constraint positions_status_check
  check (status in ('pending','open','closed','cancelled'));
alter table positions add column if not exists exit_client_order_id text;

create table if not exists news_events (
  event_id text primary key,
  kind text not null,                -- news | filing | macro
  source text not null,
  url text not null,
  headline text not null,
  summary text,
  symbols text[] not null default '{}',
  published_at timestamptz not null,
  first_seen timestamptz not null default now(),
  ai_status text not null default 'new'   -- new | done | skipped
);
create table if not exists proposals (
  id bigserial primary key,
  event_id text not null references news_events(event_id),
  ticker text not null,
  action text not null,
  confidence numeric not null,
  reason text not null,
  source text not null,
  status text not null default 'queued',  -- queued | executed | rejected | expired
  gate_detail text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create table if not exists ai_calls (
  id bigserial primary key,
  purpose text not null,
  model text not null,
  prompt_tokens int, output_tokens int, thought_tokens int,
  cost_usd numeric not null default 0,
  ok boolean not null,
  detail text,
  created_at timestamptz not null default now()
);
create table if not exists source_trust (
  source text primary key,
  trust numeric not null default 1.0,
  updated_at timestamptz not null default now()
);

-- Phase 3 additions -------------------------------------------------------
create table if not exists emails (
  message_id text primary key,
  from_addr text, subject text, received_at timestamptz,
  auth_ok boolean not null default false, auth_detail text,
  status text not null,                 -- applied | partly_applied_paused | paused_unclear | refused | info | rejected_auth | error
  applied jsonb, note text,
  reported boolean not null default false,
  created_at timestamptz not null default now()
);
create table if not exists report_log (
  id bigserial primary key,
  open_date date not null unique,       -- the US session this report precedes
  kind text not null default 'daily',
  subject text, body text,
  sent_ok boolean not null, detail text,
  created_at timestamptz not null default now()
);

-- Phase 4 additions -------------------------------------------------------
create table if not exists equity_snapshots (
  id bigserial primary key,
  equity numeric not null,
  cash numeric not null,
  created_at timestamptz not null default now()
);

-- Phase 5 additions -------------------------------------------------------
create table if not exists trust_log (
  id bigserial primary key,
  position_id bigint unique,
  source text not null,
  old_trust numeric not null,
  new_trust numeric not null,
  ret_pct numeric,
  note text,
  created_at timestamptz not null default now()
);

-- Vercel/serverless additions ----------------------------------------------
create table if not exists cycle_lock (
  id int primary key,
  locked_until timestamptz not null default 'epoch'
);
insert into cycle_lock (id) values (1) on conflict do nothing;
create table if not exists cycle_log (
  id bigserial primary key,
  at timestamptz not null default now(),
  report jsonb,
  error text
);
