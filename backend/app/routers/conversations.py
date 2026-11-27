from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field

from ..agent.engine import add_outbound, deliver
from ..audit import audit
from ..db import jsonable, tenant_tx
from ..deps import Ctx, require, tenant_ctx
from ..security import decrypt_secret
from ..whatsapp import client as wa

router = APIRouter(prefix="/api", tags=["conversations"])
WINDOW = timedelta(hours=24)


def window_open(conv: dict) -> bool:
    """Meta customer-service window: free-form messages are allowed for 24h after the customer's last message."""
    last = conv.get("last_customer_message_at")
    return conv["channel"] == "simulator" or bool(last and datetime.now(timezone.utc) - last < WINDOW)


@router.get("/conversations")
def list_conversations(status: Literal["open", "closed", "all"] = "all", assignee: Literal["ai", "human", "all"] = "all",
                       channel: Literal["whatsapp", "simulator", "all"] = "all", q: str = "", limit: int = 50,
                       ctx: Ctx = Depends(tenant_ctx)):
    sql = ("select c.*, cu.name as customer_name, cu.phone as customer_phone, cu.language as customer_language, "
           "(select body from messages m where m.conversation_id = c.id order by created_at desc limit 1) as last_message, "
           "(select count(*) from messages m where m.conversation_id = c.id) as message_count "
           "from conversations c join customers cu on cu.id = c.customer_id where true")
    p: list = []
    if status != "all":
        sql += " and c.status = %s"; p.append(status)
    if assignee != "all":
        sql += " and c.assignee = %s"; p.append(assignee)
    if channel != "all":
        sql += " and c.channel = %s"; p.append(channel)
    if q.strip():
        like = f"%{q.strip()[:80]}%"
        sql += (" and (cu.name ilike %s or cu.phone ilike %s or exists (select 1 from messages m where m.conversation_id = c.id and m.body ilike %s))")
        p += [like, like, like]
    with tenant_tx(ctx.tenant_id) as tx:
        rows = tx.q(sql + " order by c.last_message_at desc limit %s", p + [max(1, min(limit, 200))])
    return jsonable(rows)


def _load(tx, conv_id: str) -> dict:
    conv = tx.one("select * from conversations where id = %s", [conv_id])
    if not conv:
        raise HTTPException(404, "Conversation not found")
    return conv


@router.get("/conversations/{conv_id}")
def get_conversation(conv_id: str, ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        conv = _load(tx, conv_id)
        return jsonable({
            "conversation": {**conv, "window_open": window_open(conv)},
            "customer": tx.one("select * from customers where id = %s", [conv["customer_id"]]),
            "messages": tx.q("select m.*, u.full_name as staff_name from messages m left join users u on u.id = m.sender_user_id "
                             "where m.conversation_id = %s order by m.created_at limit 500", [conv_id]),
            "lead": tx.one("select * from leads where customer_id = %s order by created_at desc limit 1", [conv["customer_id"]]),
            "tool_log": tx.q("select tool, status, duration_ms, error, created_at from tool_executions where conversation_id = %s "
                             "order by created_at desc limit 30", [conv_id])})


class StaffMessage(BaseModel):
    body: str = Field(..., min_length=1, max_length=4000)


class TemplateMessage(BaseModel):
    name: str = Field(..., min_length=1, max_length=200, pattern=r"^[a-z0-9_]+$")
    language: str = Field("en", max_length=10)
    params: list[str] = Field(default_factory=list, max_length=10)


@router.post("/conversations/{conv_id}/messages")
def staff_reply(conv_id: str, body: StaffMessage, ctx: Ctx = Depends(require("handle"))):
    with tenant_tx(ctx.tenant_id) as tx:
        conv = _load(tx, conv_id)
        cust = tx.one("select opted_in from customers where id = %s", [conv["customer_id"]])
        if not cust["opted_in"]:
            raise HTTPException(409, "This customer has opted out of messages")
        if not window_open(conv):
            raise HTTPException(409, "The 24-hour WhatsApp service window has closed. Send an approved template message instead.")
        # replying is an implicit take-over so the AI does not talk over a human
        tx.q("update conversations set assignee = 'human', assigned_user_id = %s, status = 'open' where id = %s", [ctx.user.id, conv_id])
        m = add_outbound(tx, conv_id, "staff", body.body.strip(), user_id=ctx.user.id)
    result = deliver(ctx.tenant_id, str(m["id"]))
    return {"message_id": str(m["id"]), **result}


@router.post("/conversations/{conv_id}/template")
def send_template(conv_id: str, body: TemplateMessage, ctx: Ctx = Depends(require("handle"))):
    with tenant_tx(ctx.tenant_id) as tx:
        conv = _load(tx, conv_id)
        if conv["channel"] != "whatsapp":
            raise HTTPException(409, "Templates apply to WhatsApp conversations only")
        if not tx.one("select opted_in from customers where id = %s", [conv["customer_id"]])["opted_in"]:
            raise HTTPException(409, "This customer has opted out of messages")
        m = add_outbound(tx, conv_id, "staff", f"[template: {body.name}] " + " | ".join(body.params), "template",
                         meta={"template": body.model_dump()}, user_id=ctx.user.id)
        audit(tx, "message.template", actor=ctx.user.id, target=conv_id, meta={"template": body.name}, ip=ctx.ip)
    return {"message_id": str(m["id"]), **deliver(ctx.tenant_id, str(m["id"]))}


class ActionIn(BaseModel):
    action: Literal["takeover", "release", "pause", "resume", "close", "reopen"]


@router.post("/conversations/{conv_id}/action")
def conversation_action(conv_id: str, body: ActionIn, ctx: Ctx = Depends(require("handle"))):
    updates = {
        "takeover": {"assignee": "human", "assigned_user_id": ctx.user.id},
        "release": {"assignee": "ai", "assigned_user_id": None, "escalated": False, "ai_paused": False},
        "pause": {"ai_paused": True},
        "resume": {"ai_paused": False},
        "close": {"status": "closed"},
        "reopen": {"status": "open"},
    }[body.action]
    with tenant_tx(ctx.tenant_id) as tx:
        conv = _load(tx, conv_id)
        if body.action == "close":
            updates["resolved_by"] = "human" if conv["assignee"] == "human" or conv["escalated"] else "ai"
        conv = tx.update("conversations", conv_id, updates)
        audit(tx, f"conversation.{body.action}", actor=ctx.user.id, target=conv_id, ip=ctx.ip)
    return jsonable(conv)


@router.get("/whatsapp/templates")
def templates(ctx: Ctx = Depends(require("handle"))):
    with tenant_tx(ctx.tenant_id) as tx:
        acct = tx.one("select * from whatsapp_accounts where status = 'connected' order by created_at limit 1")
    if not acct:
        return {"connected": False, "templates": []}
    try:
        return {"connected": True, "templates": wa.list_templates(acct["waba_id"], decrypt_secret(acct["access_token_enc"]))}
    except Exception as e:
        raise HTTPException(502, f"Could not load templates from Meta: {str(e)[:200]}")
