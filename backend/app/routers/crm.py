"""Leads, appointments and properties."""
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator

from ..agent.engine import add_outbound, deliver
from ..agent.lang import fmt_when, t
from ..agent.tools import available_slots, lead_score
from ..audit import audit
from ..db import jsonable, tenant_tx
from ..deps import Ctx, require, require_feature, tenant_ctx

router = APIRouter(prefix="/api", tags=["crm"])


# ------------------------------------------------------------------ leads
class LeadIn(BaseModel):
    name: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, pattern=r"^\+?\d{8,15}$")
    intent: Literal["buy", "rent", "unknown"] | None = None
    budget_min: float | None = Field(None, ge=0)
    budget_max: float | None = Field(None, ge=0)
    location: str | None = Field(None, max_length=120)
    bhk: int | None = Field(None, ge=0, le=20)
    requirements: str | None = Field(None, max_length=1000)
    status: Literal["new", "contacted", "qualified", "site_visit", "won", "lost"] | None = None
    assigned_user_id: str | None = None
    follow_up_date: date | None = None


@router.get("/leads")
def list_leads(status: str = "all", q: str = "", ctx: Ctx = Depends(require_feature("leads"))):
    sql = "select l.*, u.full_name as assigned_name from leads l left join users u on u.id = l.assigned_user_id where true"
    p: list = []
    if status != "all":
        sql += " and l.status = %s"; p.append(status)
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        sql += " and (l.name ilike %s or l.phone ilike %s or l.location ilike %s)"; p += [like, like, like]
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q(sql + " order by l.created_at desc limit 300", p))


def _check_assignee(tx, user_id: str | None):
    if user_id and not tx.one("select 1 from memberships where user_id = %s", [user_id]):
        raise HTTPException(422, "Assigned person is not a member of this business")


@router.post("/leads")
def create_lead(body: LeadIn, ctx: Ctx = Depends(require_feature("leads", "handle"))):
    if not body.phone:
        raise HTTPException(422, "Phone number is required")
    data = body.model_dump(exclude_none=True)
    with tenant_tx(ctx.tenant_id) as tx:
        _check_assignee(tx, body.assigned_user_id)
        lead = tx.insert("leads", {"tenant_id": ctx.tenant_id, "source": "manual", **data})
        lead = tx.update("leads", lead["id"], {"score": lead_score(lead)})
        audit(tx, "lead.create", actor=ctx.user.id, target=str(lead["id"]), ip=ctx.ip)
    return jsonable(lead)


@router.patch("/leads/{lead_id}")
def update_lead(lead_id: str, body: LeadIn, ctx: Ctx = Depends(require_feature("leads", "handle"))):
    data = body.model_dump(exclude_unset=True)
    with tenant_tx(ctx.tenant_id) as tx:
        _check_assignee(tx, data.get("assigned_user_id"))
        if not tx.one("select 1 from leads where id = %s", [lead_id]):
            raise HTTPException(404, "Lead not found")
        lead = tx.update("leads", lead_id, {**data, "updated_at": datetime.now(timezone.utc)})
        lead = tx.update("leads", lead_id, {"score": lead_score(lead)})
        audit(tx, "lead.update", actor=ctx.user.id, target=lead_id, meta={"fields": list(data)}, ip=ctx.ip)
    return jsonable(lead)


@router.delete("/leads/{lead_id}")
def delete_lead(lead_id: str, ctx: Ctx = Depends(require_feature("leads", "manage_data"))):
    with tenant_tx(ctx.tenant_id) as tx:
        if not tx.one("delete from leads where id = %s returning id", [lead_id]):
            raise HTTPException(404, "Lead not found")
        audit(tx, "lead.delete", actor=ctx.user.id, target=lead_id, ip=ctx.ip)
    return {"ok": True}


# ------------------------------------------------------------------ appointments
class AppointmentIn(BaseModel):
    starts_at: datetime
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_phone: str = Field(..., pattern=r"^\+?\d{8,15}$")
    type: Literal["site_visit", "call", "office_meeting"] = "site_visit"
    property_id: str | None = None
    notes: str | None = Field(None, max_length=1000)


class AppointmentPatch(BaseModel):
    status: Literal["confirmed", "cancelled", "completed"]


class BlockIn(BaseModel):
    starts_at: datetime
    notes: str | None = Field(None, max_length=200)


@router.get("/appointments")
def list_appointments(start: date | None = None, end: date | None = None, ctx: Ctx = Depends(require_feature("appointments"))):
    start = start or date.today() - timedelta(days=31)
    end = end or date.today() + timedelta(days=62)
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q("select a.*, p.name as property_name, p.code as property_code from appointments a "
                             "left join properties p on p.id = a.property_id where a.starts_at >= %s and a.starts_at < %s "
                             "order by a.starts_at", [start, end + timedelta(days=1)]))


@router.get("/appointments/slots")
def slots(day: date, ctx: Ctx = Depends(require_feature("appointments"))):
    tz = ZoneInfo(ctx.tenant["timezone"])
    with tenant_tx(ctx.tenant_id) as tx:
        cfg = tx.one("select operating_hours, slot_minutes from agent_configs where tenant_id = %s", [ctx.tenant_id])
        return {"date": day.isoformat(), "slots": [s.isoformat() for s in available_slots(tx, cfg, tz, day)]}


def _insert_appt(tx, data: dict) -> dict:
    try:
        with tx.conn.transaction():
            return tx.insert("appointments", data)
    except psycopg.errors.UniqueViolation:
        raise HTTPException(409, "That time slot is already taken")


@router.post("/appointments")
def create_appointment(body: AppointmentIn, ctx: Ctx = Depends(require_feature("appointments", "handle"))):
    tz = ZoneInfo(ctx.tenant["timezone"])
    when = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=tz)
    with tenant_tx(ctx.tenant_id) as tx:
        cfg = tx.one("select operating_hours, slot_minutes from agent_configs where tenant_id = %s", [ctx.tenant_id])
        if when.astimezone(tz) not in available_slots(tx, cfg, tz, when.astimezone(tz).date()):
            raise HTTPException(409, "That time is not an available slot (outside working hours, in the past or already booked)")
        if body.property_id and not tx.one("select 1 from properties where id = %s", [body.property_id]):
            raise HTTPException(422, "Property not found")
        a = _insert_appt(tx, {"tenant_id": ctx.tenant_id, "starts_at": when, "customer_name": body.customer_name,
                              "customer_phone": body.customer_phone, "type": body.type, "property_id": body.property_id,
                              "notes": body.notes, "status": "confirmed", "created_by": "staff"})
        audit(tx, "appointment.create", actor=ctx.user.id, target=str(a["id"]), ip=ctx.ip)
    return jsonable(a)


@router.post("/appointments/block")
def block_slot(body: BlockIn, ctx: Ctx = Depends(require_feature("appointments", "handle"))):
    tz = ZoneInfo(ctx.tenant["timezone"])
    when = body.starts_at if body.starts_at.tzinfo else body.starts_at.replace(tzinfo=tz)
    with tenant_tx(ctx.tenant_id) as tx:
        a = _insert_appt(tx, {"tenant_id": ctx.tenant_id, "starts_at": when, "status": "blocked", "notes": body.notes or "Blocked",
                              "created_by": "staff", "customer_name": "— blocked —"})
    return jsonable(a)


@router.patch("/appointments/{appt_id}")
def update_appointment(appt_id: str, body: AppointmentPatch, ctx: Ctx = Depends(require_feature("appointments", "handle"))):
    """Approving a pending booking is the human-approval step; the customer is then told through their conversation."""
    tz = ZoneInfo(ctx.tenant["timezone"])
    msg_id = None
    with tenant_tx(ctx.tenant_id) as tx:
        a = tx.one("select * from appointments where id = %s", [appt_id])
        if not a:
            raise HTTPException(404, "Appointment not found")
        if a["status"] == "blocked":
            if body.status != "cancelled":
                raise HTTPException(409, "A blocked slot can only be removed")
            tx.q("delete from appointments where id = %s", [appt_id])
            return {"ok": True, "deleted": True}
        if a["status"] in ("cancelled", "completed"):
            raise HTTPException(409, f"Appointment is already {a['status']}")
        was = a["status"]
        a = tx.update("appointments", appt_id, {"status": body.status})
        audit(tx, f"appointment.{body.status}", actor=ctx.user.id, target=appt_id, meta={"from": was}, ip=ctx.ip)
        if a["conversation_id"] and body.status in ("confirmed", "cancelled") and was != body.status:
            conv = tx.one("select c.id, cu.language, cu.opted_in from conversations c join customers cu on cu.id = c.customer_id where c.id = %s",
                          [a["conversation_id"]])
            if conv and conv["opted_in"]:
                lang, when = conv["language"] or "en", fmt_when(a["starts_at"].astimezone(tz))
                ref = str(a["id"])[:8].upper()
                text = (t("booking_confirmed", lang, when=when, prop="", ref=ref, business=ctx.tenant["name"]) if body.status == "confirmed"
                        else {"en": f"Your site visit on {when} (Ref: {ref}) has been cancelled. Reply here to pick a new time.",
                              "tanglish": f"{when} site visit (Ref: {ref}) cancel aagiduchu. Pudhu time ku inga reply pannunga.",
                              "ta": f"{when} பார்வையிடல் (குறிப்பு எண்: {ref}) ரத்து செய்யப்பட்டது. புதிய நேரத்திற்கு இங்கே பதிலளிக்கவும்."}.get(lang))
                msg_id = add_outbound(tx, str(conv["id"]), "system", text, meta={"kind": f"appointment_{body.status}"})["id"]
    delivery = deliver(ctx.tenant_id, str(msg_id)) if msg_id else None
    return jsonable({**a, "customer_notification": delivery})


# ------------------------------------------------------------------ properties
class PropertyIn(BaseModel):
    code: str | None = Field(None, max_length=30, pattern=r"^[A-Za-z]{1,4}-\d{2,6}$")
    name: str = Field(..., min_length=2, max_length=160)
    location: str = Field(..., min_length=2, max_length=120)
    city: str = Field("Chennai", min_length=2, max_length=80)
    listing_type: Literal["sale", "rent"] = "sale"
    price: float = Field(..., ge=0, le=1e11)
    bhk: int = Field(..., ge=0, le=20)
    sqft: int | None = Field(None, ge=0, le=1_000_000)
    amenities: list[str] = Field(default_factory=list, max_length=40)
    description: str = Field("", max_length=4000)
    available: bool = True
    images: list[str] = Field(default_factory=list, max_length=12)
    contact_name: str | None = Field(None, max_length=120)
    contact_phone: str | None = Field(None, max_length=20)

    @field_validator("images")
    @classmethod
    def https_only(cls, v):
        for u in v:
            if not re.fullmatch(r"https://[^\s<>\"']{4,500}", u):
                raise ValueError("Image links must be public https:// URLs")
        return v


@router.get("/properties")
def list_properties(q: str = "", ctx: Ctx = Depends(tenant_ctx)):
    sql, p = "select * from properties where true", []
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        sql += " and (name ilike %s or location ilike %s or city ilike %s or code ilike %s)"; p = [like] * 4
    with tenant_tx(ctx.tenant_id) as tx:
        return jsonable(tx.q(sql + " order by created_at desc limit 500", p))


@router.post("/properties")
def create_property(body: PropertyIn, ctx: Ctx = Depends(require("manage_agent"))):
    data = body.model_dump()
    with tenant_tx(ctx.tenant_id) as tx:
        if not data["code"]:
            n = tx.val("select coalesce(max(substring(code from '\\d+$')::int), 1000) + 1 from properties where code ~ '^P-\\d+$'")
            data["code"] = f"P-{n}"
        data["code"] = data["code"].upper()
        if tx.one("select 1 from properties where upper(code) = %s", [data["code"]]):
            raise HTTPException(409, f"Property code {data['code']} already exists")
        row = tx.insert("properties", {"tenant_id": ctx.tenant_id, **data})
        audit(tx, "property.create", actor=ctx.user.id, target=str(row["id"]), ip=ctx.ip)
    return jsonable(row)


@router.put("/properties/{prop_id}")
def update_property(prop_id: str, body: PropertyIn, ctx: Ctx = Depends(require("manage_agent"))):
    data = body.model_dump()
    with tenant_tx(ctx.tenant_id) as tx:
        cur = tx.one("select code from properties where id = %s", [prop_id])
        if not cur:
            raise HTTPException(404, "Property not found")
        data["code"] = (data["code"] or cur["code"]).upper()
        if tx.one("select 1 from properties where upper(code) = %s and id <> %s", [data["code"], prop_id]):
            raise HTTPException(409, f"Property code {data['code']} already exists")
        row = tx.update("properties", prop_id, data)
        audit(tx, "property.update", actor=ctx.user.id, target=prop_id, ip=ctx.ip)
    return jsonable(row)


@router.delete("/properties/{prop_id}")
def delete_property(prop_id: str, ctx: Ctx = Depends(require("manage_agent"))):
    with tenant_tx(ctx.tenant_id) as tx:
        if not tx.one("delete from properties where id = %s returning id", [prop_id]):
            raise HTTPException(404, "Property not found")
        audit(tx, "property.delete", actor=ctx.user.id, target=prop_id, ip=ctx.ip)
    return {"ok": True}
