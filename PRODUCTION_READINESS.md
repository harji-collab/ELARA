# ELARA Commercial Launch Readiness

This is a product and operations checklist based on the current repository. Security fixes and items requiring provider credentials are separated from features already present.

## P0 — Required before onboarding a real business

- [ ] Wire the frontend to Supabase Auth. Current login/register forms call local-auth endpoints that are disabled when production is configured for Supabase.
- [ ] Complete email confirmation, password recovery, token refresh, logout/session expiry, and account linking UX.
- [ ] Run backend tests against an explicitly created local `tnai_test` database; verify tenant ID and cross-tenant object ID cases against PostgreSQL RLS.
- [ ] Add and run adversarial request-size, DOCX archive, JWT expiry, invalid-auth, webhook, admin-provisioning, and prompt-injection tests.
- [ ] Verify staging deployment settings: exact HTTPS CORS origins, HTTPS public API URL, database TLS, HSTS/CSP, disabled production docs, and required secrets.
- [ ] Complete a real WhatsApp Cloud API test with a non-customer test number, including inbound message, handoff, outbound delivery status, opt-out, and 24-hour/template rules.
- [ ] Enable database backups, preserve `ENCRYPTION_KEY`, and perform a restore drill into a separate staging database.
- [ ] Publish/review privacy notice and customer consent language, including that messages and knowledge may be sent to configured AI providers.

## P1 — Required for dependable launch operations

- [ ] Replace process-local rate limiting with trusted edge or shared storage limits; add per-account login throttling, lockout/alerting, and abuse dashboards.
- [ ] Add a durable queue/outbox for WhatsApp delivery, embedding/indexing, and other background jobs; ensure retries and idempotency survive restarts.
- [ ] Move retention scheduling to a single durable scheduler/cron and alert on failed runs.
- [ ] Set up uptime, error, queue, webhook, database, LLM latency/cost, and delivery monitoring with actionable alerts.
- [ ] Define support-access runbooks, on-call escalation, incident response, credential rotation, and customer notification procedures.
- [ ] Verify plan limits and billing state transitions against Razorpay sandbox and production webhook events; document manual billing fallback.
- [ ] Add provider dependency scanning and a regular patch cadence for Python and npm lockfiles.
- [ ] Define retention for audit, error, tool-execution, and billing records and restrict operator access.

## P2 — Commercial product work

- [ ] Add secure, expiring team invitations and onboarding emails; current team flow does not send an invitation.
- [ ] Build Meta Embedded Signup to reduce manual WhatsApp credential handling.
- [ ] Decide whether additional industry templates are in launch scope; only the real-estate agent is implemented.
- [ ] Add usage/cost reconciliation against provider invoices; current AI token costs are estimates.
- [ ] Add customer-facing subscription checkout and account self-service if required; subscription/billing structures exist, but payments are optional and admin-operated paths remain.
- [ ] Establish service-level objectives, supported volume limits, incident communications, and a documented recovery target.
- [ ] Add OCR only if scanned PDFs are an important onboarding format; current upload parser rejects documents without extractable text.

## Already present in the codebase

- Business onboarding wizard and business-specific agent configuration.
- Knowledge-base upload/text/FAQ management and retrieval.
- Customer conversations, CRM, appointments, human handoff, and simulator.
- WhatsApp Cloud API integration with manual credential entry.
- Usage metering and estimated AI cost reporting.
- Plan/subscription structures, optional Razorpay integration, and platform-admin dashboard.
- Audit/error logs, retention job, customer export/deletion, and opt-out handling.

Presence in code does not mean production configuration or live provider behaviour has been verified. See `SECURITY_AUDIT_REPORT.md` for the verification record and unresolved security findings.
