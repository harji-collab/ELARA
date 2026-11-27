# ELARA Agent

Multi-tenant AI customer-support platform for businesses in Tamil Nadu. Each business gets an isolated
workspace, its own WhatsApp Business connection, knowledge base and an AI agent that answers customers in
**Tamil, Tanglish and English**. The first complete business template is **real estate**: property search,
lead qualification and site-visit booking.

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, TypeScript, Tailwind CSS, lucide-react, Recharts, TanStack Query |
| Backend | Python, FastAPI, psycopg 3, LangGraph (tool-calling loop) |
| AI | Google Gemini (default), Groq (optional), behind one `LLMProvider` interface |
| Data | PostgreSQL (Supabase) with Row Level Security and pgvector |
| Auth | Supabase Auth in production; built-in email/password for local development |
| Messaging | Official Meta WhatsApp Cloud API, plus a built-in simulator |
| Payments | Razorpay subscriptions (optional) |

## What runs without any external account

Everything below works on a laptop with only PostgreSQL:

- Registration, onboarding wizard, owner dashboard, super-admin panel
- The **WhatsApp simulator** — same pipeline, tools and database as real WhatsApp
- A **simulated AI agent** (rule-based, clearly labelled in the UI) so the full flow can be demonstrated
- Knowledge base with a local keyword index
- All 68 automated tests

To serve real customers you add: a Gemini API key, Supabase, and a Meta WhatsApp Business app. See
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

## Local setup

Requirements: Python 3.12+, Node 20+, Docker (or any PostgreSQL 15+ with pgvector).

```bash
# 1. Database
docker compose up -d db

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                     # defaults work with the docker database
python -m app.migrate                                    # creates schema, RLS policies, plans
python -m app.seed                                       # demo business + platform admin (prints the logins)
uvicorn app.main:app --reload --port 8000

# 3. Frontend (new terminal)
cd frontend
npm install
cp .env.example .env
npm run dev                                              # http://localhost:5173
```

Demo logins created by `python -m app.seed` (local development only):

| Role | Email | Password |
|---|---|---|
| Business owner | `demo.owner@example.com` | `demo12345` |
| Platform admin | `platform.admin@example.com` | `admin12345!` |

Open **Test agent** in the dashboard and try `Anna, Chennai la 50 lakhs budget ku 2BHK irukka?`

To use a real model locally, put `GEMINI_API_KEY=...` in `backend/.env` and restart the API. The yellow
"Simulated AI mode" banner disappears when a live provider is active.

## Tests

```bash
cd backend
createdb tnai_test        # or: docker compose exec db createdb -U postgres tnai_test
TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:5432/tnai_test python -m pytest -q
cd ../frontend && npm run build      # type-check + production build
```

The suite runs against a real PostgreSQL database, so tenant-isolation tests exercise the actual RLS
policies. Coverage: authentication, tenant isolation and RBAC, knowledge retrieval, Tamil/Tanglish/English
conversations, property search, lead creation, appointment booking, WhatsApp webhooks, human hand-over,
subscription limits, privacy controls and provider request mapping.

## Project structure

```
tamilnadu-ai/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, middleware, error handlers
│   │   ├── config.py            Settings from environment variables
│   │   ├── db.py                tenant_tx (RLS-scoped) and system_tx
│   │   ├── deps.py              Authentication, tenant membership, roles, plan features
│   │   ├── security.py          Passwords, JWT, token encryption, rate limiting, HMAC checks
│   │   ├── billing.py           Plans, entitlements, usage metering, Razorpay
│   │   ├── maintenance.py       Data-retention job
│   │   ├── seed.py              Demo data
│   │   ├── agent/               engine (inbound pipeline), graph (LangGraph), tools, prompts, lang
│   │   ├── llm/                 base interface, gemini, groq, simulated, factory
│   │   ├── kb/                  extract, embed, retriever (pgvector), indexer
│   │   ├── whatsapp/            Cloud API client, webhook
│   │   └── routers/             auth, tenant, conversations, crm, kb, analytics, integrations,
│   │                            simulator, billing, admin
│   ├── tests/                   68 tests
│   ├── requirements.txt · requirements-dev.txt · Dockerfile · .env.example
├── frontend/
│   └── src/
│       ├── pages/               Landing, Auth, Onboarding, dashboard/*, admin/Admin
│       ├── components/          ui, ChatPhone, SimulatorChat, charts, ProfileForm, Logo
│       └── lib/                 api, auth, tenant, utils
├── supabase/migrations/         0001_init.sql (schema, RLS, grants, plans)
├── docs/                        API.md, DEPLOYMENT.md, SECURITY.md
├── docker-compose.yml · render.yaml · .github/workflows/ci.yml
```

## How a customer message is handled

1. **Arrival** — the WhatsApp webhook (signature verified) or the simulator calls `handle_inbound`.
   The business is resolved from the receiving phone number, never from message content.
2. **Policy checks** — opt-out, subscription, plan limit, AI paused, human assigned, escalation keywords.
3. **Agent graph** — `retrieve` (knowledge base) → `model` ⇄ `tools`, at most six steps.
4. **Tools** — validated input, tenant-scoped transaction, timeout, retry, logged in `tool_executions`.
5. **Delivery** — replies are stored, sent through the channel, and the real delivery status is recorded.

Guarantees enforced in code rather than left to the model:

- Property answers come only from rows in `properties` with `available = true`.
- A booking is written only after the customer confirms in a *later* message than the proposal; the
  confirmation text is generated by the system, and a partial unique index prevents double booking.
- Tools the business disabled or that are outside its plan are rejected.
- If the model fails twice or returns nothing, the conversation is handed to a person.

## Adding another LLM provider or industry

- **Provider:** implement `generate()` from `app/llm/base.py` and register it in `app/llm/factory.py`.
- **Industry:** add tools with the `@tool` decorator in `app/agent/tools.py`, extend the prompt, and enable
  the industry card in `frontend/src/pages/Onboarding.tsx`.

## Documentation

- [docs/API.md](docs/API.md) — all endpoints
- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) — Supabase, Render/Railway, Vercel, Meta, Razorpay
- [docs/SECURITY.md](docs/SECURITY.md) — isolation model, prompt-injection defences, backups, retention

## Known limitations

See the end of [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md#known-limitations).
