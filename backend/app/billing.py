"""Plans, entitlements and usage metering. Razorpay is optional; without keys the platform runs in
'manual billing' mode where the super-admin assigns plans."""
from datetime import datetime, timezone

import httpx

from .config import get_settings
from .db import Tx


def plan_of(tx: Tx, tenant: dict) -> dict:
    return tx.one("select * from plans where id = %s", [tenant["plan_id"]])


def _dt(v) -> datetime | None:
    if v is None or isinstance(v, datetime):
        return v
    return datetime.fromisoformat(str(v))


def entitlement(tenant: dict) -> tuple[bool, str]:
    """Is the subscription in a state where the AI agent may serve customers?"""
    if tenant["status"] == "suspended":
        return False, "account_suspended"
    st = tenant["subscription_status"]
    if st == "trialing":
        ends = _dt(tenant.get("trial_ends_at"))
        if ends and ends < datetime.now(timezone.utc):
            return False, "trial_expired"
        return True, "trialing"
    if st == "active":
        return True, "active"
    return False, f"subscription_{st}"


def conversation_limit(tenant: dict, plan: dict) -> int:
    return tenant.get("usage_limit_override") or plan["monthly_conversation_limit"]


def conversations_this_month(tx: Tx, tenant_id: str) -> int:
    return tx.val("select count(*) from conversations where tenant_id = %s and channel = 'whatsapp' "
                  "and created_at >= date_trunc('month', now())", [tenant_id])


def usage_summary(tx: Tx, tenant: dict) -> dict:
    plan = plan_of(tx, tenant)
    used = conversations_this_month(tx, tenant["id"])
    limit = conversation_limit(tenant, plan)
    cost = tx.one("select coalesce(sum(cost_usd),0) as usd, coalesce(sum(input_tokens),0) as tin, coalesce(sum(output_tokens),0) as tout, "
                  "count(*) filter (where kind='llm') as llm_calls, bool_or(simulated) as any_sim "
                  "from usage_events where tenant_id = %s and created_at >= date_trunc('month', now())", [tenant["id"]])
    ok, reason = entitlement(tenant)
    return {"plan": plan, "conversations_used": used, "conversation_limit": limit,
            "percent": round(100 * used / limit, 1) if limit else 0, "limit_reached": used >= limit,
            "entitled": ok, "entitlement_reason": reason,
            "estimated_ai_cost_usd": float(cost["usd"]), "input_tokens": cost["tin"], "output_tokens": cost["tout"],
            "llm_calls": cost["llm_calls"], "includes_simulated_usage": bool(cost["any_sim"]),
            "staff_count": tx.val("select count(*) from memberships where tenant_id = %s", [tenant["id"]]),
            "document_count": tx.val("select count(*) from kb_documents where tenant_id = %s and kind = 'file'", [tenant["id"]])}


# ------------------------------------------------------------------ Razorpay
def razorpay_configured() -> bool:
    s = get_settings()
    return bool(s.razorpay_key_id and s.razorpay_key_secret)


def razorpay_create_subscription(plan: dict, tenant: dict) -> dict:
    """Creates a Razorpay subscription for the plan (requires plans.razorpay_plan_id). Returns the API object."""
    s = get_settings()
    if not razorpay_configured():
        raise RuntimeError("Razorpay is not configured")
    if not plan.get("razorpay_plan_id"):
        raise RuntimeError(f"Plan '{plan['id']}' has no razorpay_plan_id. Create the plan in Razorpay and save its id.")
    r = httpx.post("https://api.razorpay.com/v1/subscriptions", auth=(s.razorpay_key_id, s.razorpay_key_secret), timeout=20,
                   json={"plan_id": plan["razorpay_plan_id"], "total_count": 120, "customer_notify": 1,
                         "notes": {"tenant_id": str(tenant["id"]), "plan": plan["id"]}})
    if r.status_code >= 300:
        raise RuntimeError(f"Razorpay HTTP {r.status_code}: {r.text[:200]}")
    return r.json()
