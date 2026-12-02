# ELARA Security Audit & Production Readiness

**Assessment date:** 2 December 2026
**Scope:** Static review of the tracked repository, security-sensitive working-tree changes, and safe local build/syntax checks. No production service or database was accessed.
**Overall status:** Not ready to onboard real businesses yet. Some important controls are implemented or were fixed in this workspace, but production authentication is not connected to the frontend and the backend security suite could not be executed.

## 1. Executive summary

The codebase has a thoughtful tenant-isolation design: API tenant membership is checked on each request, tenant queries run under a restricted PostgreSQL role, and the migration adds RLS policies to tenant-owned tables. Customer messages and retrieved knowledge are handled as untrusted prompt data; consequential work is performed through allow-listed, validated tools. These are meaningful controls, but their runtime behaviour has not been independently verified in this assessment.

The worktree already contained uncommitted security changes before this audit began. Those changes remove email-based platform-admin promotion, add explicit admin provisioning, harden Supabase account linking, and make demo seeding opt-in. They were reviewed and retained. I added bounded request bodies, safer password hashing, security headers, safer proxy-address handling, DOCX archive limits, and safer audit metadata. Existing legacy bcrypt hashes are upgraded after a successful login.

The most important launch blocker is an authentication integration mismatch: production configuration requires Supabase Auth, while the React login and registration screens call local-password endpoints that return `404` when `AUTH_MODE=supabase`. No Supabase sign-in client or password-reset flow is wired into the frontend. Do not onboard paying businesses until that path is implemented and verified.

## 2. Architecture observed

- **Frontend:** React 18, TypeScript, Vite, hosted from Vercel. API requests use bearer tokens. The frontend stores the access token and selected tenant ID in `localStorage` (`frontend/src/lib/api.ts`).
- **API:** FastAPI, packaged in Docker and deployed through Render. Production disables OpenAPI and Redoc.
- **Authentication:** Local email/password JWT endpoints exist for development. Production deployment configuration selects Supabase Auth; the API verifies Supabase JWTs and checks Supabase identity before linking a new identity by email.
- **Database:** PostgreSQL with a migration in `supabase/migrations/0001_init.sql`. Tenant requests call `SET LOCAL ROLE tnai_app` and pin `app.tenant_id`; platform-level work uses the more privileged `system_tx()` path.
- **AI:** Gemini by default, Groq optional, and a labelled simulated provider. LangGraph retrieves tenant knowledge and may call a bounded set of validated tools.
- **Messaging and uploads:** Meta WhatsApp Cloud API webhooks use HMAC verification. Knowledge files are parsed in memory; only extracted text is retained.
- **Commercial features already present:** onboarding, business configuration, knowledge base, conversations, handoff, CRM, WhatsApp connection, estimated usage, plan/subscription structures, platform admin pages, audit/error logs, and a retention job.

## 3. Findings and fixes

Severity describes the state before fixes in this workspace. Status explicitly separates a code change from a test or independent verification.

### HIGH — Platform-admin privilege could be granted from an email match

- **Files:** `backend/app/deps.py` (`current_user`), `backend/app/routers/admin.py`, `backend/app/provision_admin.py`, `backend/app/seed.py`.
- **Scenario:** In the prior implementation, a public user could register or sign in with an address listed in `SUPER_ADMIN_EMAILS`; authentication would insert that user into `platform_admins`. A verified mailbox match is not sufficient proof that an operator intended to grant platform-wide access.
- **Fix present:** The working tree removes email-based promotion and the HTTP bootstrap helper. Admin access is now granted by an operator-only command for an existing UUID after out-of-band identity verification. Demo seed requires explicit safe `ENV` and operator-supplied credentials and never creates an admin.
- **Status:** **Fixed in code; tests added; not executed.** The code path was reviewed, not independently verified against a running service.

### HIGH — Production login and registration cannot complete in the current frontend

- **Files:** `frontend/src/pages/Auth.tsx`, `frontend/src/lib/auth.tsx`, `backend/app/routers/auth.py`, `backend/app/config.py`, `render.yaml`.
- **Scenario:** Render selects `AUTH_MODE=supabase`. The backend then returns `404` for `/api/auth/login` and `/api/auth/register`, but the frontend always calls those endpoints and does not use the installed Supabase client. New users therefore cannot sign in through the deployed UI.
- **Fix present:** Production now fails closed if `AUTH_MODE` is not `supabase`; this blocks accidentally deploying local-password auth but does not implement Supabase frontend sign-in.
- **Status:** **Unresolved launch blocker.** Add Supabase sign-in, sign-up/confirmation, recovery, and logout/session refresh handling in the frontend, then test it end to end.

### HIGH — Unbounded request bodies on API and webhook routes

- **Files:** `backend/app/security.py`, `backend/app/main.py`, `backend/app/whatsapp/webhook.py`, `backend/app/routers/billing.py`, `backend/app/routers/kb.py`.
- **Scenario:** Signed webhook endpoints read the complete body before signature validation, and multipart parsing happens before the upload route's bounded `file.read`. A caller can send oversized bodies to consume memory, disk, parsing time, or connection capacity. Webhooks were also excluded from the rate limiter.
- **Fix present:** A streaming ASGI size limiter caps normal API bodies at 1 MiB and knowledge uploads at the configured file limit plus bounded multipart overhead. Webhook routes now pass through rate limiting.
- **Status:** **Fixed in code; not runtime-tested.** Exercise chunked and `Content-Length` requests, oversized valid uploads, and oversized/invalidly signed webhooks in the backend suite before deployment.

### MEDIUM — bcrypt silently discarded password bytes after byte 72

- **Files:** `backend/app/security.py`, `backend/app/routers/auth.py`.
- **Scenario:** Two passwords sharing the same first 72 UTF-8 bytes could authenticate as the same password. The former helper silently truncated new values.
- **Fix present:** New hashes use a domain-separated SHA-256 digest as bcrypt input. Existing bcrypt hashes remain verifiable and are upgraded after successful login.
- **Status:** **Fixed in code; focused tests added; not executed.** Legacy hashes remain subject to the former semantics until their owner successfully signs in.

### MEDIUM — Forwarded IP headers could spoof rate-limit buckets

- **Files:** `backend/app/security.py`, `backend/Dockerfile`.
- **Scenario:** A caller could rotate `X-Forwarded-For` to evade per-IP auth/API limits. Uvicorn was configured to trust forwarded headers from every peer.
- **Fix present:** The limiter uses the transport peer and ignores forwarded headers; the Docker command no longer enables trust-all proxy headers.
- **Status:** **Fixed in code; not runtime-tested.** Behind Render ingress, the transport peer may be shared by all clients. Configure a verified proxy chain or edge rate limiter before meaningful production traffic or horizontal scaling.

### MEDIUM — Browser security policy headers were incomplete

- **Files:** `frontend/vercel.json`, `backend/app/security.py`, `backend/app/config.py`.
- **Scenario:** Missing CSP left browser execution and resource loading less constrained; missing HSTS did not instruct browsers to keep using HTTPS. CORS configuration also accepted wildcard or non-HTTPS production origins.
- **Fix present:** Vercel now sets a CSP compatible with the bundled app and Google Fonts, plus HSTS. API responses set a restrictive JSON CSP and production HSTS. Production startup rejects wildcard/non-HTTPS CORS origins and a non-HTTPS public API URL.
- **Status:** **Fixed in configuration/code; frontend build passed.** Browser policy behaviour and exact deployed origins have not been independently verified.

### MEDIUM — DOCX uploads could expand far beyond their compressed size

- **Files:** `backend/app/kb/extract.py`, `backend/app/routers/kb.py`.
- **Scenario:** A small DOCX ZIP archive with many entries, extreme compression, or unsafe member names could consume excessive processing resources during parsing.
- **Fix present:** DOCX checks now bound entry count, total expanded bytes, compression ratio, encryption, and member paths before `python-docx` parses the file.
- **Status:** **Fixed in code; not covered by an executed malicious-archive test.** PDF parser resource exhaustion remains a residual concern despite the upload-size and page-count caps.

### MEDIUM — Prompt-injection audit events stored customer text

- **Files:** `backend/app/agent/engine.py`, `backend/app/audit.py`.
- **Scenario:** A suspicious customer message was copied into audit metadata, increasing exposure of personal or sensitive content to staff with audit-log access.
- **Fix present:** The event stores message length rather than an excerpt.
- **Status:** **Fixed in code; not runtime-tested.** Human-handoff notifications still intentionally contain a short customer excerpt for the business team.

### MEDIUM — Local logout does not revoke issued JWTs

- **Files:** `backend/app/security.py`, `backend/app/routers/auth.py`, `frontend/src/lib/auth.tsx`, `frontend/src/lib/api.ts`.
- **Scenario:** Logout removes a token from browser storage but does not revoke it server-side. A copied local JWT remains valid until its configured expiry (default 12 hours). The token is in `localStorage`, so any successful same-origin XSS could read it.
- **Status:** **Unresolved.** Production should use a properly integrated Supabase session lifecycle or add local token revocation/shorter access tokens and secure refresh-token rotation. CSP reduces some XSS paths but does not make localStorage equivalent to an HttpOnly cookie.

### MEDIUM — Rate limiting remains process-local and distributed brute force is possible

- **Files:** `backend/app/security.py`, `render.yaml`, `docs/DEPLOYMENT.md`.
- **Scenario:** An attacker using several source addresses or several API instances can exceed the per-process limits. The in-memory map is not shared across instances, and the peer-address choice may place all Render clients in one bucket.
- **Status:** **Partially improved; unresolved for scale.** Keep one instance and add edge/central rate limiting before onboarding volume. Add per-account login throttling and alerting.

### LOW — Local account recovery and email verification are absent

- **Files:** `backend/app/routers/auth.py`, `frontend/src/pages/Auth.tsx`.
- **Scenario:** The local auth implementation has no reset or verification flow. It is now forbidden by production startup checks, but remains an incomplete development/local-auth capability and a deployment regression risk if checks are bypassed.
- **Status:** **Unresolved product/security work.** Prefer the planned Supabase flow; otherwise implement verified email and single-use reset tokens.

## 4. Multi-tenant and API review

- **RLS:** The migration enables RLS for tables carrying `tenant_id`, creates policies using `app.tenant_id()`, revokes tenant-role access to sensitive platform fields, and makes audit logs append-only for that role.
- **Request scoping:** `X-Tenant-ID` is accepted only after a membership lookup for the authenticated user. Tenant resources are read or mutated under `tenant_tx`; foreign IDs are expected to be invisible under RLS.
- **Object-ID checks:** Existing tests exercise changed tenant IDs, cross-tenant conversation/property/lead IDs, and raw RLS reads/writes. **They were not executed**, so isolation is code-reviewed but not test-verified in this assessment.
- **SQL injection:** Reviewed route queries use parameter placeholders. Dynamic identifiers are assembled from fixed Pydantic field sets or code constants; no confirmed user-controlled SQL injection was found.
- **Authorization:** Dashboard routes use tenant role/capability dependencies; admin routes use `platform_admin`. Platform admin conversation access checks time-limited owner approval.
- **CSRF:** The app uses bearer authorization headers rather than ambient cookies, so conventional cookie CSRF is not the primary risk. XSS/token theft remains relevant because the token is in localStorage.
- **CORS:** Production validation now requires explicit HTTPS origins. The configured deployed values still need an operator review.
- **Residual trust boundary:** `system_tx()` uses the database connection's privileged role and bypasses tenant RLS by design. Keep its call sites narrow and parameterized; RLS is not a defense for platform-level code accidentally querying unscoped data.

## 5. AI, secrets, uploads, and deployment

- Prompt text labels customer input and retrieved documents as untrusted, sanitizes look-alike delimiters, limits tool loops, validates tool arguments, and checks features/allow-lists outside the model. Business retrieval runs inside tenant RLS. This does not prove resistance to every prompt injection; continue testing adversarial Tamil, Tanglish, and English prompts.
- Gemini API keys are sent in headers by the provider implementation. No frontend source reference to a Gemini/Groq secret was found. `VITE_*` values are public build-time settings; only API URL and Supabase public settings belong there.
- WhatsApp and Razorpay webhooks verify HMAC signatures. Webhook request bodies are now bounded. Live Meta, Gemini, Groq, Supabase, and Razorpay interactions were not exercised.
- `.env` files are ignored and were not printed or included in this report. Secret rotation, database TLS, backup state, and deployed environment values were not independently inspected.
- Render is configured for one instance because its rate limiter and retention loop are in-process. Retention work is not a durable queue; webhook processing can be lost if the process exits after acknowledgement.
- No Python dependency vulnerability scan was completed. Offline `npm ci` reported **0 vulnerabilities** for the frontend lockfile dependency set; this is not a substitute for an online/current advisory scan. npm also reports the installed Recharts 2 branch is inactive.

## 6. Files changed in this audit workspace

The repository already had uncommitted security changes when the audit started. Those remain mixed with the edits below; review `git diff` before committing.

- Security fixes in this turn: `backend/app/security.py`, `backend/app/config.py`, `backend/app/routers/auth.py`, `backend/app/agent/engine.py`, `backend/app/kb/extract.py`, `backend/app/main.py`, `backend/Dockerfile`, `backend/tests/conftest.py`, `backend/tests/test_security_provisioning.py`, `frontend/vercel.json`, `docs/SECURITY.md`, and `README.md`.
- Pre-existing worktree changes reviewed and retained: `backend/app/deps.py`, `backend/app/routers/admin.py`, `backend/app/seed.py`, `backend/tests/test_auth.py`, `backend/tests/test_seed_security.py`, `backend/.env.example`, `docs/DEPLOYMENT.md`, and `render.yaml`.
- This report and `PRODUCTION_READINESS.md` are new deliverables.

## 7. Tests and verification

| Check | Result | Verification level |
|---|---|---|
| `npm ci --offline --cache .npm-cache` | Passed; 0 vulnerabilities reported | Dependency install/audit output only |
| `npm run build` | Passed; TypeScript and Vite production build completed | Build verified |
| Python `compileall` for backend app/tests | Passed | Syntax verified; imports/runtime not verified |
| `git diff --check` | Passed | Whitespace/conflict-marker check |
| Backend pytest suite | **Not run** | Existing sibling environment lacked pytest and psycopg; installation did not complete in the restricted environment |
| PostgreSQL RLS/tenant tests | **Not run** | No DB test was attempted because the test dependencies and local DB connection could not be confirmed |
| Supabase/Meta/Gemini/Razorpay live checks | **Not run** | No production credentials or service access used |
| Adversarial upload/prompt tests | **Not run** | Must be run in an isolated test environment |

No fix in this report is labelled “independently verified.” The frontend build and Python syntax are verified only at those layers.

## 8. Remaining security concerns

1. Complete Supabase authentication in the frontend before production; the present UI cannot log in against production configuration.
2. Add server-side session revocation/refresh handling or rely on Supabase's verified session lifecycle once integrated.
3. Execute the backend suite against an explicitly provisioned loopback `tnai_test` database. The fixture now refuses all other database targets before schema reset.
4. Add test cases for oversized streamed requests, DOCX expansion limits, legacy-hash upgrade, admin provisioning, JWT expiry, and webhook signatures.
5. Add central/edge rate limiting and login abuse monitoring before scaling beyond one instance.
6. Verify TLS-required database connectivity, backups, restore drills, secret rotation, and Render/Vercel security headers in staging.
7. Review error/tool logs for sensitive content retention and define operational access/retention policy.
8. Review customer consent, privacy notice, and Gemini/Supabase/Meta data-processing terms for applicable Indian data-protection obligations.

## 9. Production deployment instructions

1. Implement and verify the Supabase frontend sign-in, confirmation, recovery, refresh, and logout flow. Keep production startup's `AUTH_MODE=supabase` requirement.
2. Set explicit HTTPS `CORS_ORIGINS` values and an HTTPS `PUBLIC_API_URL`; confirm the production CSP permits only required origins.
3. Set production secrets in Render's secret manager. Do not copy `.env` files into the image or Vercel bundle. Preserve and back up `ENCRYPTION_KEY` securely.
4. Use a PostgreSQL connection with TLS and a least-privileged migration/runtime arrangement. Verify `tnai_app` cannot bypass RLS and confirm RLS is enabled across all tenant tables.
5. Run migration and backend tests against staging/test databases only. The test fixture requires explicit `TEST_DATABASE_URL` pointing to loopback database `tnai_test` before it can reset schema.
6. Verify Vercel CSP/HSTS, API HSTS, CORS preflight, rate limits, body-size rejection, webhook signatures, file restrictions, RLS IDOR cases, and human handoff in staging.
7. Enable backups and complete a restore drill. Configure central monitoring, alerts, retention scheduling, and a durable queue before production traffic or multiple Render instances.
8. Rotate credentials if any value was ever committed or exposed; none were printed or inspected by this audit.

## 10. Readiness score

**Security and launch readiness: 48/100 — not ready for real customer conversations.**

The score reflects strong design elements in tenant RLS, scoped transactions, role checks, webhook signatures, tool validation, and the new hardening work. It is held down by the unusable production sign-in path, absent local revocation/recovery, unexecuted backend and RLS tests, process-local limits/background work, and unverified production operations (database TLS, backups, restore, monitoring). It is an engineering assessment, not a penetration-test certification or probability of safety.
