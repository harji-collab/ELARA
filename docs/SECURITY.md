# Security and data protection

## Tenant isolation

Two independent layers; either one alone blocks cross-tenant access.

1. **Server-side authorization.** `X-Tenant-ID` is accepted only after the authenticated user's row in
   `memberships` is found (`app/deps.py`). A non-member gets the same `403` whether or not the tenant
   exists. Other tenants' object ids return `404`.
2. **PostgreSQL Row Level Security.** Every tenant request runs in a transaction that executes
   `SET LOCAL ROLE tnai_app` and sets `app.tenant_id` (`app/db.py`). `tnai_app` has no `BYPASSRLS`; every
   table with a `tenant_id` column has a policy `tenant_id = app.tenant_id()` for both reads and writes.
   A query with no `WHERE` clause still returns only that tenant's rows, and inserting or moving a row into
   another tenant raises an error.

The tenant role additionally cannot: change `plan_id`, `status`, subscription or limits on `tenants`
(column-level grants), update or delete `audit_logs`, read `password_hash`, or read `platform_admins`.
Supabase's `anon` and `authenticated` roles have no table privileges.

The AI agent's tools run in the same RLS-scoped transactions. Tool schemas contain no tenant parameter.

Verified by `tests/test_tenant_isolation.py`.

## Platform staff access

Platform admins see business metadata, usage and health. They cannot read conversations unless the
business **owner approves** a support-access request, which is time-limited (default 24 hours) and
revocable. Requests, approvals and each view are written to the tenant's audit log. Security audit events
that quote customer text are stripped of that text in the platform-level log.

## Roles

| Capability | owner | admin | agent_manager | support_staff |
|---|:-:|:-:|:-:|:-:|
| Conversations, leads, appointments | ✓ | ✓ | ✓ | ✓ |
| AI configuration, knowledge base, properties | ✓ | ✓ | ✓ | |
| WhatsApp integration, activation | ✓ | ✓ | | |
| Team, audit log | ✓ | ✓ | | |
| Retention, delete/export customer data | ✓ | ✓ | | |
| Approve platform support access, billing | ✓ | | | |

## Prompt injection and hallucination controls

- Customer text and retrieved documents are passed as data. Retrieved passages are wrapped in a
  `<knowledge>` block, with look-alike closing tags stripped, and the system prompt states that nothing
  inside may change the rules.
- Suspicious messages are flagged on the message, written to the audit log, and add a warning to the prompt.
- An output guard blocks replies containing the prompt's canary token or rule text.
- Consequential actions do not depend on model behaviour: bookings need a customer confirmation in a later
  turn (enforced in the tool), optional staff approval, and a database uniqueness constraint; tool
  allow-lists and plan features are checked in the runner; image links are sent only from stored records.
- Inbound text is capped at 2,000 characters and agent loops at six steps.

## Secrets

- All credentials come from environment variables. The frontend receives only the Supabase URL and anon key.
- Each business's WhatsApp access token is encrypted with Fernet (`ENCRYPTION_KEY`) before storage and is
  never returned by the API.
- Passwords (local mode) are hashed with bcrypt over a domain-separated SHA-256 digest, avoiding bcrypt's
  72-byte input truncation. Existing bcrypt hashes are upgraded after the account's next successful login.
- The Gemini API key is sent in a request header, not the URL.

## Webhooks

- WhatsApp: `X-Hub-Signature-256` verified with HMAC-SHA256 and constant-time comparison. Requests without
  a valid signature are rejected; there is no unsigned development bypass (use the simulator instead).
- Razorpay: `X-Razorpay-Signature` verified the same way; events are deduplicated by event id.
- Duplicate WhatsApp deliveries are ignored using the unique `wa_message_id`.

## Uploads

Allowed types: PDF, DOCX, TXT, MD, CSV, up to 10 MB. Extension and file signature must agree. Files are
parsed in memory; only extracted text is stored, never the original file. Encrypted PDFs and PDFs over 300
pages are rejected.

## Rate limiting and headers

In-process sliding window (240/min API, 20/min auth endpoints; configurable). It uses the transport peer
address and ignores untrusted forwarded headers. Render's proxy may therefore group clients under one peer;
use a trusted edge limiter or configure a verified proxy chain before scaling. Responses carry `nosniff`,
`X-Frame-Options: DENY`, `no-referrer`, `no-store`, and a restrictive API CSP. Production responses add HSTS.
Vercel adds the application CSP and HSTS. API docs are disabled in production.

## Audit logging

`audit_logs` records sign-ins, configuration changes, team changes, take-overs, appointment decisions,
uploads, deletions, exports, admin actions and security events. It is append-only for the tenant role.

## Personal data: retention and deletion

- **Retention:** each business chooses 30 days to 3 years. A daily job deletes conversations idle longer
  than that, and customers with no remaining records. Tool and error logs are kept 90 days.
- **Erasure:** *Conversations → Delete customer data* removes the customer, messages, leads and
  appointments by cascade.
- **Export:** `GET /api/customers/{id}/export`.
- **Consent:** `STOP` opts a customer out; no automated or staff messages are sent until `START`.

Customer messages are sent to the configured LLM provider to generate replies. State this in your privacy
policy and review the provider's data-processing terms.

## Backups and recovery

The application stores all state in PostgreSQL; the API and frontend are stateless and can be redeployed
from Git.

- **Supabase:** daily backups are included on paid plans; enable **Point-in-Time Recovery** for
  production so you can restore to any minute. Free-tier projects have no backups — schedule
  `pg_dump` yourself.
- **Independent copy:** run a weekly `pg_dump --format=custom "$DATABASE_URL" > tnai-$(date +%F).dump`
  to storage outside Supabase, encrypted at rest.
- **Restore drill:** restore into a new project (`pg_restore --no-owner -d "$NEW_URL" file.dump`), point a
  staging API at it, and check *Platform admin → System health*. Do this before launch and quarterly.
- **Keys:** back up `ENCRYPTION_KEY` in a secrets manager. Without it, stored WhatsApp tokens cannot be
  decrypted and each business must reconnect.
- **Targets to agree with customers:** with PITR, recovery point of minutes and recovery time of roughly an
  hour is realistic; without it, up to 24 hours of data can be lost.

## Reporting

Operational errors are stored in `error_logs` and shown in *Platform admin → Errors*.
