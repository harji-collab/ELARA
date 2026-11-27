"""Development / demo channel: a simulated WhatsApp chat that runs the exact same agent pipeline.
Messages are stored with channel='simulator' and never touch Meta's API."""
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..agent.engine import handle_inbound
from ..db import jsonable, tenant_tx
from ..deps import Ctx, require

router = APIRouter(prefix="/api/simulator", tags=["simulator"])


class SimIn(BaseModel):
    phone: str = Field("+919000000001", pattern=r"^\+?\d{8,15}$")
    text: str = Field(..., min_length=1, max_length=2000)
    name: str | None = Field(None, max_length=60)


def _messages(tenant_id: str, phone: str) -> dict:
    with tenant_tx(tenant_id) as tx:
        conv = tx.one("select c.* from conversations c join customers cu on cu.id = c.customer_id where cu.phone = %s and c.channel = 'simulator' "
                      "order by c.last_message_at desc limit 1", [phone])
        msgs = tx.q("select id, direction, sender, type, body, media, status, meta, created_at from messages where conversation_id = %s "
                    "order by created_at", [conv["id"]]) if conv else []
    return jsonable({"conversation": conv, "messages": msgs})


@router.post("/message")
def send(body: SimIn, ctx: Ctx = Depends(require("handle"))):
    result = handle_inbound(ctx.tenant_id, "simulator", body.phone, body.text, profile_name=body.name)
    return {"result": jsonable(result), **_messages(ctx.tenant_id, body.phone)}


@router.get("/conversation")
def conversation(phone: str = "+919000000001", ctx: Ctx = Depends(require("handle"))):
    if not re.fullmatch(r"\+?\d{8,15}", phone):
        raise HTTPException(422, "Invalid phone")
    return _messages(ctx.tenant_id, phone)


@router.post("/reset")
def reset(phone: str = "+919000000001", ctx: Ctx = Depends(require("handle"))):
    """Starts a fresh simulated chat by deleting the simulator-only customer and its test data."""
    with tenant_tx(ctx.tenant_id) as tx:
        tx.q("delete from conversations where channel = 'simulator' and customer_id in (select id from customers where phone = %s)", [phone])
        tx.q("delete from customers c where phone = %s and not exists (select 1 from conversations x where x.customer_id = c.id)", [phone])
    return {"ok": True}
