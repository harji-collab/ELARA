# Deployment

Target setup: **Supabase** (database + auth), **Render or Railway** (API), **Vercel** (frontend).

## 1. Supabase

1. Create a project. Under *Database → Extensions* confirm `vector` is available (the migration enables it).
2. Copy the **direct connection** or **session pooler** URI from *Project Settings → Database*. Do not use
   the transaction pooler (port 6543): the API relies on `SET LOCAL ROLE` inside transactions and prepared
   statements.
3. Apply the schema from your machine:
   ```bash
   cd backend && DATABASE_URL='postgresql://postgres:<password>@<host>:5432/postgres' python -m app.migrate
   ```
   The same file works with `supabase db push`. The API container also runs migrations on start.
4. *Authentication → Providers → Email*: keep **Confirm email** switched on. The API links Supabase users
   to accounts by verified email address.
5. Note the project URL and the `anon` public key for the frontend. The service-role key is not used.

The migration revokes all table access from Supabase's `anon` and `authenticated` roles, so the database
cannot be read through PostgREST. All access goes through the API.

## 2. API on Render (or Railway)

Push the repository to GitHub, then on Render choose *New → Blueprint* and select `render.yaml`
(Railway: *New project → Deploy from repo*, Dockerfile path `backend/Dockerfile`, root context).

Set these environment variables:

| Variable | Value |
|---|---|
| `ENV` | `production` |
| `DATABASE_URL` | Supabase URI from step 1 |
| `AUTH_MODE` | `supabase` |
| `SUPABASE_URL` | `https://<project>.supabase.co` |
| `SUPABASE_ANON_KEY` | The project's public anon/publishable key; required for verified legacy account linking when Supabase Auth is selected |
| `SUPABASE_JWT_SECRET` | Only for older projects that sign with a shared secret; otherwise leave empty |
| `ENCRYPTION_KEY` | `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"` |
| `JWT_SECRET` | Any long random string |
| `CORS_ORIGINS` | Your Vercel URL, e.g. `https://app.example.com` |
| `PUBLIC_API_URL` | The API's public URL |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | From Google AI Studio. Confirm the current model id in Google's model list |
| `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET`, `WHATSAPP_GRAPH_VERSION` | See step 4 |
| `CRON_SECRET` | Random string (optional external cron) |

The API refuses to start in production if `JWT_SECRET`, `ENCRYPTION_KEY`, `WHATSAPP_APP_SECRET`, or
the Supabase URL/public key when `AUTH_MODE=supabase` are missing. Health check: `GET /api/health`.

Keep `ENCRYPTION_KEY` safe and unchanged: it decrypts every business's WhatsApp token.

### Platform administrator provisioning

Platform admin privileges are never granted by registration or login, and an email match alone is not trusted.
After the administrator account already exists, verify the account owner's identity out of band, obtain that
account's user UUID, then run `ENV=production python -m app.provision_admin <user-uuid>` from the backend
service shell and type the UUID when prompted. This command only grants the role to an existing account; it
does not create accounts or change passwords. Existing rows in `platform_admins` are preserved.

Demo seeding is separate: `python -m app.seed` requires the process environment to explicitly set
`ENV=development` or `ENV=test`, plus operator-supplied `DEMO_OWNER_EMAIL` and `DEMO_OWNER_PASSWORD`.
It refuses production and never creates a platform administrator or prints credentials.

## 3. Frontend on Vercel

Import the repository, set **Root Directory** to `frontend`, and add:

| Variable | Value |
|---|---|
| `VITE_API_URL` | The API's public URL |
| `VITE_SUPABASE_URL` | Supabase project URL |
| `VITE_SUPABASE_ANON_KEY` | Supabase anon key |

Then add the Vercel domain to `CORS_ORIGINS` on the API and to *Supabase → Authentication → URL
configuration*.

## 4. Meta WhatsApp Cloud API

Platform operator, once:

1. Create a Meta app (type *Business*) at developers.facebook.com and add the **WhatsApp** product.
2. *App settings → Basic*: copy the **App secret** into `WHATSAPP_APP_SECRET`.
3. *WhatsApp → Configuration → Webhook*: callback URL `https://<api>/api/webhooks/whatsapp`, verify token =
   `WHATSAPP_VERIFY_TOKEN`. Subscribe to the **messages** field.
4. Set `WHATSAPP_GRAPH_VERSION` to the Graph API version shown in your app dashboard.
5. Complete Meta business verification and app review for `whatsapp_business_messaging` and
   `whatsapp_business_management` before onboarding other businesses' numbers.

Each business, in *Integrations*:

1. Phone number ID and WhatsApp Business Account ID from *WhatsApp → API Setup*.
2. A permanent **System User** access token with both WhatsApp permissions.
3. *Verify & connect*. The API calls Meta with the token and shows `connected` only if Meta accepts it.
4. The business's WABA must be subscribed to your app so its events reach the webhook
   (`POST /{waba-id}/subscribed_apps` with the business's token, or via Embedded Signup).

Messaging rules the platform enforces: free-form replies only within 24 hours of the customer's last
message; outside it staff must send an approved template; customers who send `STOP` are not messaged until
they send `START`.

## 5. Razorpay (optional)

1. Create one Razorpay **Plan** per tier and save each id in *Platform admin → Plans & limits*.
2. Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`.
3. Add a webhook to `https://<api>/api/webhooks/razorpay` for the `subscription.*` events.

Without these, plan buttons are disabled and the platform admin assigns plans manually.

## 6. Go-live checklist

- [ ] *Platform admin → System health* shows no configuration problems and RLS enabled on all tables
- [ ] LLM provider is live (not "Simulated"); *Integrations → Test connection* succeeds
- [ ] A test WhatsApp message gets a reply and its status moves to delivered
- [ ] Demo accounts from `app.seed` do not exist in the production database
- [ ] Supabase backups are enabled (see SECURITY.md)
- [ ] Token prices in `LLM_PRICE_*` match your provider's current pricing
- [ ] Privacy policy and customer consent wording reviewed for the DPDP Act with your legal adviser

## Known limitations

- **Simulated agent is not AI.** Without an LLM key the agent is a rule-based stand-in that handles the
  coded real-estate intents only. It exists for demos and tests.
- **Live Gemini, Groq, Meta and Razorpay calls were not exercised** in the build environment because no
  credentials were available. Their request/response handling is covered by tests against mocked HTTP,
  and the model ids and Graph API version in `.env.example` should be checked against current provider
  documentation before launch.
- **Local keyword retrieval** matches shared words, not meaning. Use Gemini embeddings in production, and
  re-index documents after switching (documents indexed with a different embedder are ignored).
- **Only the real-estate template is implemented.** Other industries are shown as "coming soon".
- **WhatsApp onboarding is manual credential entry.** Meta Embedded Signup is not implemented.
- **Inbound media** (images, documents, voice notes) is recorded with its Meta media id but not downloaded
  or interpreted; the agent asks the customer to type instead. Outbound images are supported.
- **Single API instance assumed.** Rate limiting and the daily retention loop are in-process. Before
  scaling out, move rate limiting to Redis or the platform edge, and trigger retention from one external
  cron using `POST /api/internal/retention/run`.
- **Background work uses FastAPI background tasks**, not a durable queue. A crash between receiving a
  webhook and replying loses that reply; Meta's retry is deduplicated only after the message is stored.
  Add a queue (for example Supabase pgmq or Redis) for high volume.
- **Scanned PDFs** need OCR before upload.
- **Appointments** are one booking per time slot per business, generated from working hours.
- **Team invitations** do not send email; in Supabase mode the invited person signs up with that address.
- **Usage costs are estimates** from token counts and configured prices, not provider invoices.
