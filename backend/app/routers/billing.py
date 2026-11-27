import json

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..audit import audit, log_error
from ..billing import razorpay_configured, razorpay_create_subscription, usage_summary
from ..config import get_settings
from ..db import jsonable, system_tx, tenant_tx
from ..deps import Ctx, require, tenant_ctx
from ..security import verify_hmac_sha256

router = APIRouter(prefix="/api", tags=["billing"])


class SubscribeIn(BaseModel):
    plan_id: str


@router.get("/billing")
def billing(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable({"usage": usage_summary(tx, ctx.tenant),
                         "plans": tx.q("select * from plans where active order by sort"),
                         "subscription_status": ctx.tenant["subscription_status"], "trial_ends_at": ctx.tenant["trial_ends_at"],
                         "payments": {"razorpay_configured": razorpay_configured(), "key_id": get_settings().razorpay_key_id or None}})


@router.post("/billing/subscribe")
def subscribe(body: SubscribeIn, ctx: Ctx = Depends(require("manage_billing"))):
    with system_tx() as tx:
        plan = tx.one("select * from plans where id = %s and active", [body.plan_id])
        if not plan:
            raise HTTPException(404, "Plan not found")
        if not razorpay_configured():
            raise HTTPException(409, "Online payments are not configured on this platform yet. Contact the platform team to change your plan.")
        try:
            sub = razorpay_create_subscription(plan, ctx.tenant)
        except RuntimeError as e:
            raise HTTPException(502, str(e))
        tx.q("update tenants set razorpay_subscription_id = %s where id = %s", [sub["id"], ctx.tenant_id])
        audit(tx, "billing.subscription_created", tenant_id=ctx.tenant_id, actor=ctx.user.id, meta={"plan": plan["id"]}, ip=ctx.ip)
    return {"subscription_id": sub["id"], "checkout_url": sub.get("short_url"), "status": sub.get("status")}


@router.post("/webhooks/razorpay")
async def razorpay_webhook(request: Request):
    s = get_settings()
    raw = await request.body()
    if not verify_hmac_sha256(s.razorpay_webhook_secret, raw, request.headers.get("x-razorpay-signature")):
        raise HTTPException(401, "Invalid signature")
    event = json.loads(raw)
    etype = event.get("event", "")
    sub = ((event.get("payload") or {}).get("subscription") or {}).get("entity") or {}
    notes = sub.get("notes") or {}
    event_id = request.headers.get("x-razorpay-event-id")
    status = {"subscription.activated": "active", "subscription.charged": "active", "subscription.pending": "past_due",
              "subscription.halted": "past_due", "subscription.cancelled": "cancelled", "subscription.completed": "cancelled"}.get(etype)
    with system_tx() as tx:
        t = tx.one("select id from tenants where razorpay_subscription_id = %s", [sub.get("id")]) if sub.get("id") else None
        if event_id and tx.one("select 1 from billing_events where event_id = %s", [event_id]):
            return {"ok": True, "duplicate": True}
        tx.q("insert into billing_events (tenant_id, event_id, event_type, payload) values (%s,%s,%s,%s)",
             [t["id"] if t else None, event_id, etype, {"subscription_id": sub.get("id"), "status": sub.get("status")}])
        if t and status:
            plan_ok = notes.get("plan") and tx.one("select 1 from plans where id = %s", [notes.get("plan")])
            tx.q("update tenants set subscription_status = %s, plan_id = coalesce(%s, plan_id) where id = %s",
                 [status, notes.get("plan") if plan_ok and status == "active" else None, t["id"]])
            audit(tx, f"billing.{etype}", tenant_id=str(t["id"]), actor_type="system")
        elif not t:
            log_error("razorpay.webhook", f"{etype} for unknown subscription {sub.get('id')}")
    return {"ok": True}
