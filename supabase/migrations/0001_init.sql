-- ELARA Agent — initial schema
-- Works on Supabase Postgres and plain Postgres 15+ with pgvector.
-- Tenant isolation model:
--   * The backend connects with a privileged login role, then for every tenant-scoped
--     transaction runs `SET LOCAL ROLE tnai_app` and sets `app.tenant_id`.
--   * tnai_app is subject to Row Level Security on every tenant table.
--   * Supabase's `anon` / `authenticated` roles get NO access: all data access goes through the API.

create extension if not exists vector;
create extension if not exists pgcrypto;

create schema if not exists app;

do $$ begin
  if not exists (select 1 from pg_roles where rolname = 'tnai_app') then
    create role tnai_app nologin;
  end if;
end $$;
do $$ begin
  execute format('grant tnai_app to %I', current_user);
exception when others then null;
end $$;

create or replace function app.tenant_id() returns uuid language sql stable as
$$ select nullif(current_setting('app.tenant_id', true), '')::uuid $$;

-- ---------------------------------------------------------------- platform tables
create table plans (
  id text primary key,
  name text not null,
  price_inr integer not null,
  monthly_conversation_limit integer not null,
  max_staff integer not null,
  max_whatsapp_numbers integer not null,
  max_documents integer not null,
  features jsonb not null default '{}',
  razorpay_plan_id text,
  sort integer not null default 0,
  active boolean not null default true
);

create table users (
  id uuid primary key default gen_random_uuid(),
  email text not null unique,
  password_hash text,
  full_name text not null default '',
  created_at timestamptz not null default now()
);

create table platform_admins (
  user_id uuid primary key references users(id) on delete cascade,
  created_at timestamptz not null default now()
);

create table tenants (
  id uuid primary key default gen_random_uuid(),
  name text not null,
  slug text not null unique,
  industry text not null default 'real_estate',
  status text not null default 'onboarding' check (status in ('onboarding','active','suspended')),
  suspended_reason text,
  plan_id text not null default 'professional' references plans(id),
  subscription_status text not null default 'trialing'
    check (subscription_status in ('trialing','active','past_due','cancelled')),
  trial_ends_at timestamptz,
  razorpay_customer_id text,
  razorpay_subscription_id text,
  onboarding_step integer not null default 1,
  profile jsonb not null default '{}',
  timezone text not null default 'Asia/Kolkata',
  data_retention_days integer not null default 365 check (data_retention_days between 30 and 3650),
  usage_limit_override integer,
  created_at timestamptz not null default now()
);

create table memberships (
  tenant_id uuid not null references tenants(id) on delete cascade,
  user_id uuid not null references users(id) on delete cascade,
  role text not null check (role in ('owner','admin','agent_manager','support_staff')),
  created_at timestamptz not null default now(),
  primary key (tenant_id, user_id)
);
create index on memberships (user_id);

-- ---------------------------------------------------------------- tenant tables
create table agent_configs (
  tenant_id uuid primary key references tenants(id) on delete cascade,
  agent_name text not null default 'Priya',
  business_description text not null default '',
  personality text not null default 'Warm, respectful and helpful. Speaks like a friendly local sales assistant.',
  greeting text not null default 'Vanakkam! How can I help you today?',
  languages jsonb not null default '["ta","tanglish","en"]',
  response_style text not null default 'concise' check (response_style in ('concise','detailed','friendly','formal')),
  operating_hours jsonb not null default '{"mon":["09:00","18:00"],"tue":["09:00","18:00"],"wed":["09:00","18:00"],"thu":["09:00","18:00"],"fri":["09:00","18:00"],"sat":["09:00","18:00"],"sun":null}',
  slot_minutes integer not null default 60 check (slot_minutes in (30,60,90,120)),
  escalation_rules jsonb not null default '{"keywords":["complaint","legal","refund","manager"],"on_low_confidence":true,"max_ai_turns":30}',
  allowed_tools jsonb not null default '["search_properties","get_property_details","send_property_images","check_availability","create_lead","update_lead","book_appointment","get_business_faq","escalate_to_human","notify_business_owner"]',
  knowledge_enabled boolean not null default true,
  require_booking_approval boolean not null default false,
  ai_enabled boolean not null default true,
  session_timeout_hours integer not null default 24,
  memory_messages integer not null default 20,
  updated_at timestamptz not null default now()
);

create table whatsapp_accounts (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  phone_number_id text not null unique,
  waba_id text not null,
  display_phone text,
  verified_name text,
  access_token_enc text not null,
  status text not null default 'unverified' check (status in ('unverified','connected','error')),
  last_verified_at timestamptz,
  last_error text,
  created_at timestamptz not null default now()
);
create index on whatsapp_accounts (tenant_id);

create table customers (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  phone text not null,
  name text,
  language text,
  opted_in boolean not null default true,
  opted_out_at timestamptz,
  created_at timestamptz not null default now(),
  unique (tenant_id, phone)
);

create table conversations (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  customer_id uuid not null references customers(id) on delete cascade,
  channel text not null check (channel in ('whatsapp','simulator')),
  whatsapp_account_id uuid references whatsapp_accounts(id) on delete set null,
  status text not null default 'open' check (status in ('open','closed')),
  assignee text not null default 'ai' check (assignee in ('ai','human')),
  assigned_user_id uuid references users(id) on delete set null,
  ai_paused boolean not null default false,
  escalated boolean not null default false,
  escalation_reason text,
  resolved_by text check (resolved_by in ('ai','human')),
  state jsonb not null default '{}',
  ai_turns integer not null default 0,
  last_message_at timestamptz not null default now(),
  last_customer_message_at timestamptz,
  created_at timestamptz not null default now()
);
create index on conversations (tenant_id, last_message_at desc);
create index on conversations (tenant_id, customer_id);

create table messages (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  conversation_id uuid not null references conversations(id) on delete cascade,
  direction text not null check (direction in ('in','out')),
  sender text not null check (sender in ('customer','ai','staff','system')),
  sender_user_id uuid references users(id) on delete set null,
  type text not null default 'text' check (type in ('text','image','document','template','audio','video','other')),
  body text not null default '',
  media jsonb,
  wa_message_id text,
  status text not null default 'received' check (status in ('received','queued','sent','delivered','read','failed')),
  error text,
  attempts integer not null default 0,
  response_ms integer,
  meta jsonb not null default '{}',
  created_at timestamptz not null default now()
);
create index on messages (tenant_id, conversation_id, created_at);
create unique index messages_wa_id on messages (wa_message_id) where wa_message_id is not null;

create table properties (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  code text not null,
  name text not null,
  location text not null,
  city text not null default 'Chennai',
  listing_type text not null default 'sale' check (listing_type in ('sale','rent')),
  price numeric(14,2) not null check (price >= 0),
  bhk integer not null check (bhk between 0 and 20),
  sqft integer check (sqft >= 0),
  amenities jsonb not null default '[]',
  description text not null default '',
  available boolean not null default true,
  images jsonb not null default '[]',
  contact_name text,
  contact_phone text,
  request_count integer not null default 0,
  created_at timestamptz not null default now(),
  unique (tenant_id, code)
);
create index on properties (tenant_id, available, city);

create table leads (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  customer_id uuid references customers(id) on delete cascade,
  conversation_id uuid references conversations(id) on delete set null,
  name text,
  phone text not null,
  intent text not null default 'unknown' check (intent in ('buy','rent','unknown')),
  budget_min numeric(14,2),
  budget_max numeric(14,2),
  location text,
  bhk integer,
  requirements text,
  status text not null default 'new' check (status in ('new','contacted','qualified','site_visit','won','lost')),
  score integer not null default 0,
  assigned_user_id uuid references users(id) on delete set null,
  follow_up_date date,
  source text not null default 'ai',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index on leads (tenant_id, created_at desc);

create table appointments (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  customer_id uuid references customers(id) on delete cascade,
  lead_id uuid references leads(id) on delete set null,
  property_id uuid references properties(id) on delete set null,
  conversation_id uuid references conversations(id) on delete set null,
  type text not null default 'site_visit' check (type in ('site_visit','call','office_meeting')),
  status text not null default 'confirmed' check (status in ('pending_approval','confirmed','cancelled','completed','blocked')),
  starts_at timestamptz not null,
  customer_name text,
  customer_phone text,
  notes text,
  created_by text not null default 'ai',
  created_at timestamptz not null default now()
);
-- One active booking per slot: makes double-booking impossible even under races.
create unique index appointments_slot_unique on appointments (tenant_id, starts_at)
  where status in ('pending_approval','confirmed','blocked');

create table kb_documents (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  kind text not null check (kind in ('file','faq','text')),
  title text not null,
  filename text,
  mime text,
  size_bytes integer,
  raw_text text not null default '',
  question text,
  answer text,
  status text not null default 'pending' check (status in ('pending','processing','indexed','failed')),
  error text,
  chunk_count integer not null default 0,
  embedding_model text,
  created_by uuid references users(id) on delete set null,
  created_at timestamptz not null default now(),
  indexed_at timestamptz
);
create index on kb_documents (tenant_id, created_at desc);

create table kb_chunks (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  document_id uuid not null references kb_documents(id) on delete cascade,
  idx integer not null,
  content text not null,
  embedding vector(768) not null
);
create index on kb_chunks (tenant_id, document_id);
create index kb_chunks_embedding on kb_chunks using hnsw (embedding vector_cosine_ops);

create table tool_executions (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  conversation_id uuid references conversations(id) on delete cascade,
  tool text not null,
  input jsonb not null default '{}',
  output jsonb,
  status text not null check (status in ('ok','error','timeout','rejected')),
  error text,
  attempts integer not null default 1,
  duration_ms integer not null default 0,
  created_at timestamptz not null default now()
);
create index on tool_executions (tenant_id, created_at desc);

create table usage_events (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  kind text not null check (kind in ('llm','embedding','whatsapp_message')),
  provider text not null,
  model text,
  input_tokens integer not null default 0,
  output_tokens integer not null default 0,
  cost_usd numeric(12,6) not null default 0,
  simulated boolean not null default false,
  created_at timestamptz not null default now()
);
create index on usage_events (tenant_id, created_at);

create table notifications (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  kind text not null,
  title text not null,
  body text not null default '',
  data jsonb not null default '{}',
  read boolean not null default false,
  created_at timestamptz not null default now()
);
create index on notifications (tenant_id, created_at desc);

create table support_access_grants (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid not null references tenants(id) on delete cascade,
  admin_user_id uuid not null references users(id) on delete cascade,
  reason text not null,
  status text not null default 'requested' check (status in ('requested','approved','denied','revoked')),
  decided_by uuid references users(id) on delete set null,
  expires_at timestamptz,
  created_at timestamptz not null default now()
);
create index on support_access_grants (tenant_id, created_at desc);

create table audit_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid references tenants(id) on delete cascade,
  actor_user_id uuid references users(id) on delete set null,
  actor_type text not null default 'user' check (actor_type in ('user','platform_admin','system','ai')),
  action text not null,
  target text,
  meta jsonb not null default '{}',
  ip text,
  created_at timestamptz not null default now()
);
create index on audit_logs (tenant_id, created_at desc);

create table error_logs (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid references tenants(id) on delete cascade,
  source text not null,
  message text not null,
  detail text,
  created_at timestamptz not null default now()
);
create index on error_logs (created_at desc);

create table billing_events (
  id uuid primary key default gen_random_uuid(),
  tenant_id uuid references tenants(id) on delete cascade,
  provider text not null default 'razorpay',
  event_id text unique,
  event_type text not null,
  payload jsonb not null default '{}',
  created_at timestamptz not null default now()
);

-- ---------------------------------------------------------------- row level security
do $$
declare t text;
begin
  foreach t in array array[
    'agent_configs','whatsapp_accounts','customers','conversations','messages','properties','leads',
    'appointments','kb_documents','kb_chunks','tool_executions','usage_events','notifications',
    'support_access_grants','memberships','audit_logs','error_logs','billing_events'
  ] loop
    execute format('alter table %I enable row level security', t);
    execute format(
      'create policy tenant_isolation on %I for all to tnai_app using (tenant_id = app.tenant_id()) with check (tenant_id = app.tenant_id())', t);
    execute format('grant select, insert, update, delete on %I to tnai_app', t);
  end loop;
end $$;

-- audit logs are append-only for the tenant role
revoke update, delete on audit_logs from tnai_app;

alter table tenants enable row level security;
create policy tenant_self on tenants for select to tnai_app using (id = app.tenant_id());
create policy tenant_self_update on tenants for update to tnai_app using (id = app.tenant_id()) with check (id = app.tenant_id());
grant select on tenants to tnai_app;
-- tenants may only edit their own profile fields; plan, status and limits are platform-controlled
grant update (name, industry, profile, timezone, data_retention_days, onboarding_step) on tenants to tnai_app;

alter table users enable row level security;
create policy users_same_tenant on users for select to tnai_app
  using (exists (select 1 from memberships m where m.user_id = users.id and m.tenant_id = app.tenant_id()));
grant select (id, email, full_name, created_at) on users to tnai_app;

alter table plans enable row level security;
create policy plans_read on plans for select to tnai_app using (true);
grant select on plans to tnai_app;

alter table platform_admins enable row level security;  -- no policy: invisible to tenants

grant usage on schema app to tnai_app;
grant usage on schema public to tnai_app;

-- Supabase: block direct PostgREST access for anon/authenticated (API-only data access).
do $$
declare r text;
begin
  foreach r in array array['anon','authenticated'] loop
    if exists (select 1 from pg_roles where rolname = r) then
      execute format('revoke all on all tables in schema public from %I', r);
      execute format('alter default privileges in schema public revoke all on tables from %I', r);
    end if;
  end loop;
end $$;

-- ---------------------------------------------------------------- seed plans
insert into plans (id, name, price_inr, monthly_conversation_limit, max_staff, max_whatsapp_numbers, max_documents, features, sort) values
 ('starter','Starter',1999,500,2,1,0,
  '{"knowledge_base":false,"leads":false,"appointments":false,"advanced_analytics":false,"custom_config":false,"priority_support":false}',1),
 ('professional','Professional',4999,2000,5,1,50,
  '{"knowledge_base":true,"leads":true,"appointments":true,"advanced_analytics":true,"custom_config":false,"priority_support":false}',2),
 ('business','Business',12999,10000,25,3,500,
  '{"knowledge_base":true,"leads":true,"appointments":true,"advanced_analytics":true,"custom_config":true,"priority_support":true}',3);
