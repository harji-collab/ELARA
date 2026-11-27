import re
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field, field_validator

from ..agent.tools import REGISTRY
from ..audit import audit
from ..billing import usage_summary
from ..config import get_settings
from ..db import jsonable, system_tx, tenant_tx
from ..deps import CAPS, Ctx, require, tenant_ctx
from ..kb.indexer import upsert_profile_document
from ..security import hash_password
from .auth import INDUSTRIES

router = APIRouter(prefix="/api", tags=["tenant"])
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class ProfileIn(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    industry: str | None = None
    timezone: str | None = Field(None, max_length=60)
    data_retention_days: int | None = Field(None, ge=30, le=3650)
    onboarding_step: int | None = Field(None, ge=1, le=8)
    profile: dict | None = None

    @field_validator("profile")
    @classmethod
    def clean(cls, v):
        if v is None:
            return v
        allowed = ("description", "address", "city", "phone", "email", "website", "areas")
        return {k: str(v[k])[:1000] for k in allowed if v.get(k) is not None}


class ConfigIn(BaseModel):
    agent_name: str | None = Field(None, min_length=1, max_length=40)
    business_description: str | None = Field(None, max_length=2000)
    personality: str | None = Field(None, max_length=600)
    greeting: str | None = Field(None, min_length=1, max_length=500)
    languages: list[Literal["ta", "tanglish", "en"]] | None = None
    response_style: Literal["concise", "detailed", "friendly", "formal"] | None = None
    operating_hours: dict | None = None
    slot_minutes: Literal[30, 60, 90, 120] | None = None
    escalation_rules: dict | None = None
    allowed_tools: list[str] | None = None
    knowledge_enabled: bool | None = None
    require_booking_approval: bool | None = None
    ai_enabled: bool | None = None
    session_timeout_hours: int | None = Field(None, ge=1, le=168)
    memory_messages: int | None = Field(None, ge=4, le=60)

    @field_validator("operating_hours")
    @classmethod
    def hours(cls, v):
        if v is None:
            return v
        out = {}
        for d in DAYS:
            h = v.get(d)
            if not h:
                out[d] = None
                continue
            if (not isinstance(h, list) or len(h) != 2 or not all(isinstance(x, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", x) for x in h)
                    or h[0] >= h[1]):
                raise ValueError(f"Invalid hours for {d}; expected ['HH:MM','HH:MM'] with open before close")
            out[d] = h
        return out

    @field_validator("allowed_tools")
    @classmethod
    def tools(cls, v):
        if v is not None and (bad := [x for x in v if x not in REGISTRY]):
            raise ValueError(f"Unknown tools: {bad}")
        return v

    @field_validator("escalation_rules")
    @classmethod
    def rules(cls, v):
        if v is None:
            return v
        kws = [str(k).strip()[:40] for k in (v.get("keywords") or []) if str(k).strip()][:30]
        return {"keywords": kws, "on_low_confidence": bool(v.get("on_low_confidence", True)),
                "max_ai_turns": max(3, min(int(v.get("max_ai_turns") or 30), 200))}


@router.get("/tenant")
def get_tenant(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        cfg = tx.one("select * from agent_configs where tenant_id = %s", [ctx.tenant_id])
        usage = usage_summary(tx, ctx.tenant)
        unread = tx.val("select count(*) from notifications where read = false")
    return jsonable({"tenant": ctx.tenant, "role": ctx.role, "capabilities": [c for c in CAPS if ctx.can(c)], "config": cfg,
                     "usage": usage, "unread_notifications": unread,
                     "llm": {"provider": get_settings().active_llm, "simulated": get_settings().active_llm == "simulated"}})


@router.patch("/tenant")
def update_tenant(body: ProfileIn, bg: BackgroundTasks, ctx: Ctx = Depends(require("manage_agent"))):
    data = body.model_dump(exclude_none=True)
    if "industry" in data and data["industry"] not in INDUSTRIES:
        raise HTTPException(422, "Unknown industry")
    if "data_retention_days" in data and not ctx.can("manage_data"):
        raise HTTPException(403, "Only owners and admins can change data retention")
    if "profile" in data:
        data["profile"] = {**(ctx.tenant.get("profile") or {}), **data["profile"]}
    with tenant_tx(ctx.tenant_id) as tx:
        t = tx.update("tenants", ctx.tenant_id, data)
        audit(tx, "tenant.update", actor=ctx.user.id, meta={"fields": list(data)}, ip=ctx.ip)
    if "profile" in data or "name" in data:
        bg.add_task(upsert_profile_document, ctx.tenant_id)
    return jsonable(t)


@router.post("/tenant/activate")
def activate(ctx: Ctx = Depends(require("manage_integrations"))):
    """Go live. Plan / status columns are platform-controlled, so this runs as a system transaction after authorization."""
    with system_tx() as tx:
        t = tx.one("update tenants set status = 'active', onboarding_step = 8 where id = %s and status = 'onboarding' returning *", [ctx.tenant_id])
        if not t:
            raise HTTPException(409, "Business is already active or is suspended")
        audit(tx, "tenant.activate", tenant_id=ctx.tenant_id, actor=ctx.user.id, ip=ctx.ip)
    return jsonable(t)


@router.get("/agent-config")
def get_config(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        cfg = tx.one("select * from agent_configs where tenant_id = %s", [ctx.tenant_id])
    tools = [{"name": d.name, "description": d.description, "requires_feature": d.feature,
              "available_in_plan": not d.feature or ctx.feature(d.feature)} for d in REGISTRY.values()]
    return jsonable({"config": cfg, "tools": tools})


@router.put("/agent-config")
def put_config(body: ConfigIn, bg: BackgroundTasks, ctx: Ctx = Depends(require("manage_agent"))):
    data = body.model_dump(exclude_none=True)
    if not data:
        raise HTTPException(422, "Nothing to update")
    sets = ", ".join(f"{k} = %({k})s" for k in data)
    with tenant_tx(ctx.tenant_id) as tx:
        cfg = tx.one(f"update agent_configs set {sets}, updated_at = now() where tenant_id = %(tid)s returning *", {**data, "tid": ctx.tenant_id})
        audit(tx, "agent_config.update", actor=ctx.user.id, meta={"fields": list(data)}, ip=ctx.ip)
    if "operating_hours" in data or "business_description" in data:
        bg.add_task(upsert_profile_document, ctx.tenant_id)
    return jsonable(cfg)


# ------------------------------------------------------------------ team
class MemberIn(BaseModel):
    email: EmailStr
    full_name: str = Field("", max_length=120)
    role: Literal["admin", "agent_manager", "support_staff"]
    password: str | None = Field(None, min_length=8, max_length=128)


class RoleIn(BaseModel):
    role: Literal["admin", "agent_manager", "support_staff"]


@router.get("/team")
def team(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q("select u.id, u.email, u.full_name, m.role, m.created_at from memberships m join users u on u.id = m.user_id "
                             "order by m.created_at"))


@router.post("/team")
def add_member(body: MemberIn, ctx: Ctx = Depends(require("manage_team"))):
    s = get_settings()
    with system_tx() as tx:  # user rows are platform-level; authorization was checked by require()
        count = tx.val("select count(*) from memberships where tenant_id = %s", [ctx.tenant_id])
        if count >= ctx.plan["max_staff"]:
            raise HTTPException(402, f"Your plan allows {ctx.plan['max_staff']} team members. Upgrade to add more.")
        u = tx.one("select id from users where email = %s", [body.email.lower()])
        if not u:
            if s.auth_mode == "local" and not body.password:
                raise HTTPException(422, "Set a temporary password (min 8 characters) for the new team member")
            u = tx.one("insert into users (email, password_hash, full_name) values (%s,%s,%s) returning id",
                       [body.email.lower(), hash_password(body.password) if body.password and s.auth_mode == "local" else None, body.full_name])
        if tx.one("select 1 from memberships where tenant_id = %s and user_id = %s", [ctx.tenant_id, u["id"]]):
            raise HTTPException(409, "This person is already on the team")
        tx.q("insert into memberships (tenant_id, user_id, role) values (%s,%s,%s)", [ctx.tenant_id, u["id"], body.role])
        audit(tx, "team.add", tenant_id=ctx.tenant_id, actor=ctx.user.id, target=str(u["id"]), meta={"role": body.role}, ip=ctx.ip)
    return {"id": str(u["id"]), "email": body.email.lower(), "role": body.role}


@router.patch("/team/{user_id}")
def change_role(user_id: str, body: RoleIn, ctx: Ctx = Depends(require("manage_team"))):
    with tenant_tx(ctx.tenant_id) as tx:
        m = tx.one("select role from memberships where user_id = %s", [user_id])
        if not m:
            raise HTTPException(404, "Team member not found")
        if m["role"] == "owner":
            raise HTTPException(403, "The owner's role cannot be changed")
        tx.q("update memberships set role = %s where user_id = %s", [body.role, user_id])
        audit(tx, "team.role_change", actor=ctx.user.id, target=user_id, meta={"role": body.role}, ip=ctx.ip)
    return {"ok": True}


@router.delete("/team/{user_id}")
def remove_member(user_id: str, ctx: Ctx = Depends(require("manage_team"))):
    with tenant_tx(ctx.tenant_id) as tx:
        m = tx.one("select role from memberships where user_id = %s", [user_id])
        if not m:
            raise HTTPException(404, "Team member not found")
        if m["role"] == "owner":
            raise HTTPException(403, "The owner cannot be removed")
        tx.q("delete from memberships where user_id = %s", [user_id])
        audit(tx, "team.remove", actor=ctx.user.id, target=user_id, ip=ctx.ip)
    return {"ok": True}


# ------------------------------------------------------------------ notifications, audit, privacy, support access
@router.get("/notifications")
def notifications(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q("select * from notifications order by created_at desc limit 50"))


@router.post("/notifications/read")
def read_notifications(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        tx.q("update notifications set read = true where read = false")
    return {"ok": True}


@router.get("/audit-logs")
def audit_logs(ctx: Ctx = Depends(require("manage_team"))):
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q("select a.id, a.action, a.actor_type, a.target, a.meta, a.created_at, u.email as actor_email from audit_logs a "
                             "left join users u on u.id = a.actor_user_id order by a.created_at desc limit 200"))


@router.get("/customers/{customer_id}/export")
def export_customer(customer_id: str, ctx: Ctx = Depends(require("manage_data"))):
    with tenant_tx(ctx.tenant_id) as tx:
        c = tx.one("select * from customers where id = %s", [customer_id])
        if not c:
            raise HTTPException(404, "Customer not found")
        data = {"customer": c,
                "messages": tx.q("select m.direction, m.sender, m.type, m.body, m.created_at from messages m join conversations c on c.id = m.conversation_id "
                                 "where c.customer_id = %s order by m.created_at", [customer_id]),
                "leads": tx.q("select * from leads where customer_id = %s", [customer_id]),
                "appointments": tx.q("select * from appointments where customer_id = %s", [customer_id])}
        audit(tx, "customer.export", actor=ctx.user.id, target=customer_id, ip=ctx.ip)
    return jsonable(data)


@router.delete("/customers/{customer_id}")
def delete_customer(customer_id: str, ctx: Ctx = Depends(require("manage_data"))):
    """Right-to-erasure: removes the customer and, by cascade, conversations, messages, leads and appointments."""
    with tenant_tx(ctx.tenant_id) as tx:
        if not tx.one("delete from customers where id = %s returning id", [customer_id]):
            raise HTTPException(404, "Customer not found")
        audit(tx, "customer.delete", actor=ctx.user.id, target=customer_id, ip=ctx.ip)
    return {"ok": True}


class DecisionIn(BaseModel):
    approve: bool
    hours: int = Field(24, ge=1, le=168)


@router.get("/support-access")
def support_access(ctx: Ctx = Depends(require("manage_team"))):
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q("select * from support_access_grants order by created_at desc limit 50"))


@router.post("/support-access/{grant_id}/decide")
def decide_support(grant_id: str, body: DecisionIn, ctx: Ctx = Depends(require("approve_support"))):
    with tenant_tx(ctx.tenant_id) as tx:
        g = tx.one("select * from support_access_grants where id = %s", [grant_id])
        if not g:
            raise HTTPException(404, "Request not found")
        if body.approve:
            if g["status"] != "requested":
                raise HTTPException(409, "This request was already decided")
            status, exp = "approved", datetime.now(timezone.utc) + timedelta(hours=body.hours)
        else:
            status, exp = ("revoked" if g["status"] == "approved" else "denied"), None
        g = tx.update("support_access_grants", grant_id, {"status": status, "expires_at": exp, "decided_by": ctx.user.id})
        audit(tx, f"support_access.{status}", actor=ctx.user.id, target=grant_id, ip=ctx.ip)
    return jsonable(g)
