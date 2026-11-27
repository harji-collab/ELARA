import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse

from ..agent.engine import handle_inbound
from ..audit import log_error
from ..config import get_settings
from ..db import system_tx
from ..security import verify_hmac_sha256

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])
ORDER = {"queued": 0, "sent": 1, "delivered": 2, "read": 3}


@router.get("/whatsapp")
def verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"),
           challenge: str = Query("", alias="hub.challenge")):
    s = get_settings()
    if mode == "subscribe" and s.whatsapp_verify_token and token == s.whatsapp_verify_token:
        return PlainTextResponse(challenge)
    raise HTTPException(403, "Verification failed")


def parse_message(m: dict) -> tuple[str, str, dict | None]:
    """-> (type, text, media)"""
    kind = m.get("type", "other")
    if kind == "text":
        return "text", (m.get("text") or {}).get("body", ""), None
    if kind in ("interactive", "button"):
        i = m.get(kind) or {}
        reply = i.get("button_reply") or i.get("list_reply") or {}
        return "text", reply.get("title") or i.get("text") or "", None
    if kind in ("image", "document", "audio", "video"):
        obj = m.get(kind) or {}
        return kind, obj.get("caption", ""), {"id": obj.get("id"), "mime_type": obj.get("mime_type"), "filename": obj.get("filename")}
    return "other", "", {"wa_type": kind}


def _process(tenant_id: str, account_id: str, msg: dict, name: str | None) -> None:
    try:
        kind, text, media = parse_message(msg)
        handle_inbound(tenant_id, "whatsapp", "+" + str(msg["from"]).lstrip("+"), text, kind, media, msg.get("id"), account_id, name)
    except Exception as e:
        log_error("whatsapp.inbound", "failed to process inbound message", repr(e), tenant_id)


def _status(st: dict) -> None:
    new = st.get("status")
    errs = st.get("errors") or []
    err = "; ".join(f"{e.get('code')}: {e.get('title') or e.get('message')}" for e in errs)[:500] or None
    with system_tx() as tx:
        row = tx.one("select id, status from messages where wa_message_id = %s", [st.get("id")])
        if not row:
            return
        if new == "failed":
            tx.q("update messages set status = 'failed', error = %s where id = %s", [err, row["id"]])
        elif new in ORDER and ORDER[new] > ORDER.get(row["status"], -1):  # never move backwards (events arrive out of order)
            tx.q("update messages set status = %s where id = %s", [new, row["id"]])


@router.post("/whatsapp")
async def receive(request: Request, bg: BackgroundTasks):
    s = get_settings()
    raw = await request.body()
    if not verify_hmac_sha256(s.whatsapp_app_secret, raw, request.headers.get("x-hub-signature-256"), prefix="sha256="):
        raise HTTPException(401, "Invalid signature")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON")
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value") or {}
            pnid = (value.get("metadata") or {}).get("phone_number_id")
            if not pnid:
                continue
            with system_tx() as tx:  # route by the receiving number: the tenant is derived server-side, never from the payload body
                acct = tx.one("select id, tenant_id from whatsapp_accounts where phone_number_id = %s", [str(pnid)])
            if not acct:
                log_error("whatsapp.webhook", f"event for unknown phone_number_id {pnid}")
                continue
            names = {c.get("wa_id"): (c.get("profile") or {}).get("name") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                bg.add_task(_process, str(acct["tenant_id"]), str(acct["id"]), m, names.get(m.get("from")))
            for st in value.get("statuses", []):
                bg.add_task(_status, st)
    return {"received": True}  # acknowledge fast; work continues in the background
