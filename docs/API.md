# API reference

Generated from the FastAPI OpenAPI schema (`python scripts/gen_api_docs.py`). Interactive docs are served at `/docs` when `ENV` is not `production`.

## Conventions

- **Authentication:** `Authorization: Bearer <token>`. In local mode the token comes from `POST /api/auth/login`; in Supabase mode it is the Supabase session access token.
- **Tenant scope:** every business endpoint needs `X-Tenant-ID: <uuid>`. The server checks the caller's membership of that tenant before doing anything, then runs all SQL under Row Level Security for that tenant.
- **Errors:** JSON `{"detail": "message"}`. `401` not signed in, `403` not allowed / not a member, `402` feature or quota not in plan, `404` not found (also returned for other tenants' objects), `409` conflict, `422` validation, `429` rate limited.
- **Roles:** `owner` > `admin` > `agent_manager` > `support_staff`. See `backend/app/deps.py` (`CAPS`) for the capability matrix.

## Auth

_Public / bearer token_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/auth/config` | Auth Config |
| `POST` | `/api/auth/login` | Login |
| `POST` | `/api/auth/register` | Register |
| `GET` | `/api/me` | Me |
| `GET` | `/api/public/plans` | Public Plans |
| `POST` | `/api/tenants` | Create Tenant |

## Tenant

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/agent-config` | Get Config |
| `PUT` | `/api/agent-config` | Put Config |
| `GET` | `/api/audit-logs` | Audit Logs |
| `DELETE` | `/api/customers/{customer_id}` | Right-to-erasure: removes the customer and, by cascade, conversations, messages, leads and appointments. |
| `GET` | `/api/customers/{customer_id}/export` | Export Customer |
| `GET` | `/api/notifications` | Notifications |
| `POST` | `/api/notifications/read` | Read Notifications |
| `GET` | `/api/support-access` | Support Access |
| `POST` | `/api/support-access/{grant_id}/decide` | Decide Support |
| `GET` | `/api/team` | Team |
| `POST` | `/api/team` | Add Member |
| `DELETE` | `/api/team/{user_id}` | Remove Member |
| `PATCH` | `/api/team/{user_id}` | Change Role |
| `GET` | `/api/tenant` | Get Tenant |
| `PATCH` | `/api/tenant` | Update Tenant |
| `POST` | `/api/tenant/activate` | Go live. Plan / status columns are platform-controlled, so this runs as a system transaction after authorization. |

## Conversations

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/conversations` | List Conversations |
| `GET` | `/api/conversations/{conv_id}` | Get Conversation |
| `POST` | `/api/conversations/{conv_id}/action` | Conversation Action |
| `POST` | `/api/conversations/{conv_id}/messages` | Staff Reply |
| `POST` | `/api/conversations/{conv_id}/template` | Send Template |
| `GET` | `/api/whatsapp/templates` | Templates |

## Crm

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/appointments` | List Appointments |
| `POST` | `/api/appointments` | Create Appointment |
| `POST` | `/api/appointments/block` | Block Slot |
| `GET` | `/api/appointments/slots` | Slots |
| `PATCH` | `/api/appointments/{appt_id}` | Approving a pending booking is the human-approval step; the customer is then told through their conversation. |
| `GET` | `/api/leads` | List Leads |
| `POST` | `/api/leads` | Create Lead |
| `DELETE` | `/api/leads/{lead_id}` | Delete Lead |
| `PATCH` | `/api/leads/{lead_id}` | Update Lead |
| `GET` | `/api/properties` | List Properties |
| `POST` | `/api/properties` | Create Property |
| `DELETE` | `/api/properties/{prop_id}` | Delete Property |
| `PUT` | `/api/properties/{prop_id}` | Update Property |

## Knowledge

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/kb/documents` | Documents |
| `DELETE` | `/api/kb/documents/{doc_id}` | Delete Document |
| `POST` | `/api/kb/documents/{doc_id}/reindex` | Reindex |
| `POST` | `/api/kb/faqs` | Add Faq |
| `PUT` | `/api/kb/faqs/{doc_id}` | Edit Faq |
| `POST` | `/api/kb/search` | Lets the business test what the agent would retrieve for a question. |
| `POST` | `/api/kb/text` | Add Text |
| `POST` | `/api/kb/upload` | Upload |

## Analytics

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/analytics/detail` | Detail |
| `GET` | `/api/analytics/overview` | Overview |

## Integrations

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/integrations/llm/test` | Test Llm |
| `GET` | `/api/integrations/status` | Reports real connection states only: nothing is shown as connected unless a live check succeeded. |
| `POST` | `/api/integrations/whatsapp` | Stores the business's own Cloud API credentials (token encrypted at rest) and verifies them live with Meta. |
| `DELETE` | `/api/integrations/whatsapp/{acct_id}` | Disconnect Whatsapp |
| `POST` | `/api/integrations/whatsapp/{acct_id}/verify` | Verify Whatsapp |

## Simulator

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/simulator/conversation` | Conversation |
| `POST` | `/api/simulator/message` | Send |
| `POST` | `/api/simulator/reset` | Starts a fresh simulated chat by deleting the simulator-only customer and its test data. |

## Billing

_Bearer token + X-Tenant-ID_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/billing` | Billing |
| `POST` | `/api/billing/subscribe` | Subscribe |
| `POST` | `/api/webhooks/razorpay` | Razorpay Webhook |

## Webhooks

_Signature-verified, no bearer token_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/webhooks/whatsapp` | Verify |
| `POST` | `/api/webhooks/whatsapp` | Receive |

## Admin

_Bearer token of a platform admin_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/admin/audit-logs` | Audit Logs |
| `GET` | `/api/admin/errors` | Errors |
| `GET` | `/api/admin/health` | Health |
| `GET` | `/api/admin/overview` | Overview |
| `GET` | `/api/admin/plans` | Plans |
| `PATCH` | `/api/admin/plans/{plan_id}` | Patch Plan |
| `GET` | `/api/admin/tenants` | Tenants |
| `PATCH` | `/api/admin/tenants/{tenant_id}` | Patch Tenant |
| `GET` | `/api/admin/tenants/{tenant_id}/conversations` | Support Conversations |
| `GET` | `/api/admin/tenants/{tenant_id}/conversations/{conv_id}` | Support Conversation |
| `GET` | `/api/admin/tenants/{tenant_id}/support-access` | List Access |
| `POST` | `/api/admin/tenants/{tenant_id}/support-access` | Request Access |

## System

_Public health / cron secret_

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Health |
| `POST` | `/api/internal/retention/run` | Retention |

## WhatsApp webhook payloads

`POST /api/webhooks/whatsapp` accepts Meta's standard `whatsapp_business_account` webhook body and requires a valid `X-Hub-Signature-256` header computed with `WHATSAPP_APP_SECRET`. The receiving business is resolved from `entry[].changes[].value.metadata.phone_number_id`. Message statuses (`sent`, `delivered`, `read`, `failed`) update the stored outbound message.

## Simulator example

```bash
curl -X POST $API/api/simulator/message \
  -H "Authorization: Bearer $TOKEN" -H "X-Tenant-ID: $TENANT" -H 'Content-Type: application/json' \
  -d '{"phone": "+919000000001", "text": "Anna, Chennai la 50 lakhs budget ku 2BHK irukka?"}'
```
