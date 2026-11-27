"""Super-admin API. Platform operators see business metadata, usage and health — never message contents,
unless the business owner approved a time-limited support-access grant. Every admin action is audited."""
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..audit import audit
from ..billing import razorpay_configured
from ..config import get_settings
from ..db import jsonable, pool, system_tx, tenant_tx
from ..deps import User, platform_admin
from ..kb.embed import get_embedder
from ..llm.factory import get_llm
from ..security import hash_password

router = APIRouter(prefix="/api/admin", tags=["admin"])

TENANT_STATS = """
select t.id, t.name, t.slug, t.industry, t.status, t.suspended_reason, t.plan_id, t.subscription_status, t.trial_ends_at,
       t.onboarding_step, t.usage_limit_override, t.created_at,
       p.monthly_conversation_limit,
       (select count(*) from conversations c where c.tenant_id = t.id and c.channel = 'whatsapp' and c.created_at >= date_trunc('month', now())) as conversations_month,
       (select count(*) from conversations c where c.tenant_id = t.id) as conversations_total,
       (select coalesce(sum(cost_usd),0) from usage_events u where u.tenant_id = t.id and u.created_at >= date_trunc('month', now())) as cost_month_usd,
       (select count(*) from memberships m where m.tenant_id = t.id) as staff,
       (select count(*) from whatsapp_accounts w where w.tenant_id = t.id and w.status = 'connected') as whatsapp_connected,
       (select u.email from memberships m join users u on u.id = m.user_id where m.tenant_id = t.id and m.role = 'owner' limit 1) as owner_email
from tenants t join plans p on p.id = t.plan_id
"""


@router.get("/overview")
def overview(admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        t = tx.one("select count(*) as total, count(*) filter (where status = 'active') as active, "
                   "count(*) filter (where status = 'onboarding') as onboarding, count(*) filter (where status = 'suspended') as suspended, "
                   "count(*) filter (where subscription_status = 'active') as paying, "
                   "count(*) filter (where subscription_status = 'trialing') as trialing from tenants")
        u = tx.one("select coalesce(sum(cost_usd),0) as cost, coalesce(sum(input_tokens + output_tokens),0) as tokens, "
                   "count(*) filter (where kind = 'llm') as llm_calls, count(*) filter (where simulated) as simulated_calls "
                   "from usage_events where created_at >= date_trunc('month', now())")
        mrr = tx.val("select coalesce(sum(p.price_inr),0) from tenants t join plans p on p.id = t.plan_id where t.subscription_status = 'active'")
        return jsonable({
            "businesses": t, "mrr_inr": mrr,
            "conversations_total": tx.val("select count(*) from conversations"),
            "conversations_month": tx.val("select count(*) from conversations where created_at >= date_trunc('month', now())"),
            "messages_total": tx.val("select count(*) from messages"),
            "ai_usage_month": u,
            "errors_24h": tx.val("select count(*) from error_logs where created_at > now() - interval '24 hours'"),
            "by_plan": tx.q("select plan_id, count(*) as count from tenants group by plan_id order by plan_id"),
            "by_industry": tx.q("select industry, count(*) as count from tenants group by industry order by count desc"),
            "onboarding": tx.q("select onboarding_step as step, count(*) as count from tenants where status = 'onboarding' group by 1 order by 1"),
            "daily": tx.q("select to_char(d, 'YYYY-MM-DD') as day, "
                          "(select count(*) from conversations c where c.created_at::date = d::date) as conversations, "
                          "(select count(*) from tenants t where t.created_at::date = d::date) as signups "
                          "from generate_series(current_date - 29, current_date, '1 day') d order by d")})


@router.get("/tenants")
def tenants(admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        return jsonable(tx.q(TENANT_STATS + " order by t.created_at desc limit 500"))


class TenantPatch(BaseModel):
    status: Literal["active", "suspended", "onboarding"] | None = None
    suspended_reason: str | None = Field(None, max_length=300)
    plan_id: str | None = None
    subscription_status: Literal["trialing", "active", "past_due", "cancelled"] | None = None
    usage_limit_override: int | None = Field(None, ge=0, le=10_000_000)
    extend_trial_days: int | None = Field(None, ge=1, le=90)


@router.patch("/tenants/{tenant_id}")
def patch_tenant(tenant_id: str, body: TenantPatch, admin: User = Depends(platform_admin)):
    data = body.model_dump(exclude_unset=True)
    days = data.pop("extend_trial_days", None)
    if data.get("status") == "suspended" and not (data.get("suspended_reason") or "").strip():
        raise HTTPException(422, "A reason is required to suspend an account")
    if data.get("status") in ("active", "onboarding"):
        data["suspended_reason"] = None
    if "usage_limit_override" in data and data["usage_limit_override"] == 0:
        data["usage_limit_override"] = None
    with system_tx() as tx:
        if not tx.one("select 1 from tenants where id = %s", [tenant_id]):
            raise HTTPException(404, "Business not found")
        if data.get("plan_id") and not tx.one("select 1 from plans where id = %s", [data["plan_id"]]):
            raise HTTPException(422, "Unknown plan")
        if days:
            data["trial_ends_at"] = datetime.now(timezone.utc) + timedelta(days=days)
            data.setdefault("subscription_status", "trialing")
        t = tx.update("tenants", tenant_id, data)
        audit(tx, "admin.tenant_update", tenant_id=tenant_id, actor=admin.id, actor_type="platform_admin",
              meta={k: str(v) for k, v in data.items()})
    return jsonable(t)


class PlanPatch(BaseModel):
    name: str | None = Field(None, max_length=40)
    price_inr: int | None = Field(None, ge=0, le=10_000_000)
    monthly_conversation_limit: int | None = Field(None, ge=1, le=10_000_000)
    max_staff: int | None = Field(None, ge=1, le=10_000)
    max_whatsapp_numbers: int | None = Field(None, ge=1, le=100)
    max_documents: int | None = Field(None, ge=0, le=100_000)
    razorpay_plan_id: str | None = Field(None, max_length=60)
    active: bool | None = None


@router.get("/plans")
def plans(admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        return jsonable(tx.q("select p.*, (select count(*) from tenants t where t.plan_id = p.id) as tenants from plans p order by sort"))


@router.patch("/plans/{plan_id}")
def patch_plan(plan_id: str, body: PlanPatch, admin: User = Depends(platform_admin)):
    data = body.model_dump(exclude_unset=True)
    with system_tx() as tx:
        if not tx.one("select 1 from plans where id = %s", [plan_id]):
            raise HTTPException(404, "Plan not found")
        p = tx.update("plans", plan_id, data)
        audit(tx, "admin.plan_update", actor=admin.id, actor_type="platform_admin", target=plan_id, meta=data)
    return jsonable(p)


@router.get("/health")
def health(admin: User = Depends(platform_admin)):
    s = get_settings()
    llm, emb = get_llm(), get_embedder()
    with system_tx() as tx:
        db = tx.one("select version() as version, pg_database_size(current_database()) as bytes, "
                    "(select extversion from pg_extension where extname = 'vector') as pgvector")
        stats = tx.one("select count(*) filter (where status = 'failed' and created_at > now() - interval '24 hours') as failed_messages_24h, "
                       "count(*) filter (where direction = 'out' and created_at > now() - interval '24 hours') as outbound_24h from messages")
        tools = tx.one("select count(*) as total, count(*) filter (where status <> 'ok') as not_ok, coalesce(avg(duration_ms),0)::int as avg_ms "
                       "from tool_executions where created_at > now() - interval '24 hours'")
        kb_failed = tx.val("select count(*) from kb_documents where status = 'failed'")
        rls_off = tx.q("select relname from pg_class c join pg_namespace n on n.oid = c.relnamespace where n.nspname = 'public' "
                       "and c.relkind = 'r' and not c.relrowsecurity and relname not in ('schema_migrations','users','plans')")
    p = pool().get_stats()
    return jsonable({
        "database": {"status": "connected", **db, "pool_size": p.get("pool_size"), "pool_available": p.get("pool_available")},
        "row_level_security": {"ok": not rls_off, "tables_without_rls": [r["relname"] for r in rls_off]},
        "llm": {"provider": llm.name, "model": llm.model, "simulated": llm.simulated},
        "embeddings": {"name": emb.name, "simulated": emb.simulated},
        "whatsapp_platform": {"verify_token_set": bool(s.whatsapp_verify_token), "app_secret_set": bool(s.whatsapp_app_secret),
                              "graph_version": s.whatsapp_graph_version},
        "razorpay": {"configured": razorpay_configured(), "webhook_secret_set": bool(s.razorpay_webhook_secret)},
        "auth_mode": s.auth_mode, "environment": s.env, "config_problems": s.validate_for_production(),
        "messages": stats, "tools_24h": tools, "kb_failed_documents": kb_failed})


@router.get("/errors")
def errors(admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        return jsonable(tx.q("select e.id, e.source, e.message, e.detail, e.created_at, t.name as tenant_name from error_logs e "
                             "left join tenants t on t.id = e.tenant_id order by e.created_at desc limit 200"))


@router.get("/audit-logs")
def audit_logs(admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        # security events can quote a customer's message: the excerpt stays in the tenant's own log, not here
        return jsonable(tx.q("select a.id, a.action, a.actor_type, a.target, case when a.action like 'security.%%' then '{}'::jsonb else a.meta end as meta, "
                             "a.created_at, u.email as actor_email, t.name as tenant_name "
                             "from audit_logs a left join users u on u.id = a.actor_user_id left join tenants t on t.id = a.tenant_id "
                             "where a.actor_type = 'platform_admin' or a.action like 'support_access.%%' or a.action like 'security.%%' "
                             "order by a.created_at desc limit 200"))


# ------------------------------------------------------------------ authorised support access
class AccessRequest(BaseModel):
    reason: str = Field(..., min_length=10, max_length=500)


@router.get("/tenants/{tenant_id}/support-access")
def list_access(tenant_id: str, admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        return jsonable(tx.q("select * from support_access_grants where tenant_id = %s and admin_user_id = %s order by created_at desc limit 20",
                             [tenant_id, admin.id]))


@router.post("/tenants/{tenant_id}/support-access")
def request_access(tenant_id: str, body: AccessRequest, admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        if not tx.one("select 1 from tenants where id = %s", [tenant_id]):
            raise HTTPException(404, "Business not found")
        g = tx.one("insert into support_access_grants (tenant_id, admin_user_id, reason) values (%s,%s,%s) returning *",
                   [tenant_id, admin.id, body.reason])
        tx.q("insert into notifications (tenant_id, kind, title, body, data) values (%s,'support_access',%s,%s,%s)",
             [tenant_id, "Platform support requests access to your conversations", body.reason, {"grant_id": str(g["id"])}])
        audit(tx, "support_access.requested", tenant_id=tenant_id, actor=admin.id, actor_type="platform_admin", target=str(g["id"]),
              meta={"reason": body.reason})
    return jsonable(g)


def _grant(tx, tenant_id: str, admin_id: str) -> dict:
    g = tx.one("select * from support_access_grants where tenant_id = %s and admin_user_id = %s and status = 'approved' "
               "and expires_at > now() order by expires_at desc limit 1", [tenant_id, admin_id])
    if not g:
        raise HTTPException(403, "No active support-access grant. Request access and wait for the business owner to approve it.")
    return g


@router.get("/tenants/{tenant_id}/conversations")
def support_conversations(tenant_id: str, admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        g = _grant(tx, tenant_id, admin.id)
        audit(tx, "support_access.used", tenant_id=tenant_id, actor=admin.id, actor_type="platform_admin", target="conversations.list",
              meta={"grant_id": str(g["id"])})
    with tenant_tx(tenant_id) as tx:  # still RLS-scoped to the one approved tenant
        return jsonable(tx.q("select c.id, c.channel, c.status, c.assignee, c.last_message_at, cu.name as customer_name, "
                             "(select count(*) from messages m where m.conversation_id = c.id) as message_count "
                             "from conversations c join customers cu on cu.id = c.customer_id order by c.last_message_at desc limit 100"))


@router.get("/tenants/{tenant_id}/conversations/{conv_id}")
def support_conversation(tenant_id: str, conv_id: str, admin: User = Depends(platform_admin)):
    with system_tx() as tx:
        g = _grant(tx, tenant_id, admin.id)
        audit(tx, "support_access.used", tenant_id=tenant_id, actor=admin.id, actor_type="platform_admin", target=f"conversation:{conv_id}",
              meta={"grant_id": str(g["id"])})
    with tenant_tx(tenant_id) as tx:
        msgs = tx.q("select direction, sender, type, body, status, error, created_at from messages where conversation_id = %s order by created_at", [conv_id])
        tools = tx.q("select tool, status, error, duration_ms, created_at from tool_executions where conversation_id = %s order by created_at", [conv_id])
    return jsonable({"messages": msgs, "tool_log": tools})


class AdminIn(BaseModel):
    email: str = Field(..., max_length=200)
    password: str = Field(..., min_length=10, max_length=128)


def bootstrap_admin(email: str, password: str) -> None:
    """CLI helper: python -m app.seed --admin (local auth mode)."""
    with system_tx() as tx:
        u = tx.one("insert into users (email, password_hash, full_name) values (%s,%s,'Platform Admin') "
                   "on conflict (email) do update set password_hash = excluded.password_hash returning id", [email.lower(), hash_password(password)])
        tx.q("insert into platform_admins (user_id) values (%s) on conflict do nothing", [u["id"]])
