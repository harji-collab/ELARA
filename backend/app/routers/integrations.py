from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..audit import audit
from ..billing import razorpay_configured
from ..config import get_settings
from ..db import jsonable, system_tx, tenant_tx
from ..deps import Ctx, require, tenant_ctx
from ..kb.embed import get_embedder
from ..llm.factory import get_llm
from ..security import decrypt_secret, encrypt_secret, mask
from ..whatsapp import client as wa

router = APIRouter(prefix="/api/integrations", tags=["integrations"])


class WhatsAppIn(BaseModel):
    phone_number_id: str = Field(..., pattern=r"^\d{5,30}$")
    waba_id: str = Field(..., pattern=r"^\d{5,30}$")
    access_token: str = Field(..., min_length=20, max_length=1000)


def _public(a: dict) -> dict:
    return {k: a[k] for k in ("id", "phone_number_id", "waba_id", "display_phone", "verified_name", "status", "last_verified_at",
                              "last_error", "created_at")} | {"access_token": mask("x" * 12)}


@router.get("/status")
def status(ctx: Ctx = Depends(tenant_ctx)):
    """Reports real connection states only: nothing is shown as connected unless a live check succeeded."""
    s = get_settings()
    with tenant_tx(ctx.tenant_id) as tx:
        accounts = tx.q("select * from whatsapp_accounts order by created_at")
        db_ok = tx.val("select 1") == 1
        vec = tx.val("select extversion from pg_extension where extname = 'vector'")
    llm, emb = get_llm(), get_embedder()
    return jsonable({
        "whatsapp": {"accounts": [_public(a) for a in accounts],
                     "webhook_url": f"{s.public_api_url.rstrip('/')}/api/webhooks/whatsapp",
                     "platform_ready": bool(s.whatsapp_verify_token and s.whatsapp_app_secret),
                     "max_numbers": ctx.plan["max_whatsapp_numbers"]},
        "llm": {"provider": llm.name, "model": llm.model, "simulated": llm.simulated,
                "status": "simulated" if llm.simulated else "configured"},
        "embeddings": {"name": emb.name, "simulated": emb.simulated},
        "database": {"status": "connected" if db_ok else "error", "pgvector": vec},
        "billing": {"razorpay": "configured" if razorpay_configured() else "not_configured"},
        "auth": {"mode": s.auth_mode}})


@router.post("/llm/test")
def test_llm(ctx: Ctx = Depends(require("manage_integrations"))):
    llm = get_llm()
    if llm.simulated:
        return {"ok": False, "simulated": True, "detail": "No LLM API key is configured on the server; the simulated agent is in use."}
    ok, detail = llm.ping()  # type: ignore[attr-defined]
    return {"ok": ok, "simulated": False, "provider": llm.name, "model": llm.model, "detail": detail}


def _verify(acct_id: str, tenant_id: str, phone_number_id: str, token: str) -> dict:
    try:
        info = wa.verify_number(phone_number_id, token)
        upd = {"status": "connected", "display_phone": info.get("display_phone_number"), "verified_name": info.get("verified_name"),
               "last_error": None}
    except Exception as e:
        upd = {"status": "error", "last_error": str(e)[:400]}
    with tenant_tx(tenant_id) as tx:
        sets = ", ".join(f"{k} = %({k})s" for k in upd)
        return tx.one(f"update whatsapp_accounts set {sets}, last_verified_at = now() where id = %(id)s returning *", {**upd, "id": acct_id})


@router.post("/whatsapp")
def connect_whatsapp(body: WhatsAppIn, ctx: Ctx = Depends(require("manage_integrations"))):
    """Stores the business's own Cloud API credentials (token encrypted at rest) and verifies them live with Meta."""
    with system_tx() as tx:  # phone_number_id uniqueness is global: checked outside tenant scope
        other = tx.one("select tenant_id from whatsapp_accounts where phone_number_id = %s", [body.phone_number_id])
    if other and str(other["tenant_id"]) != ctx.tenant_id:
        raise HTTPException(409, "This WhatsApp number is already connected to another business")
    with tenant_tx(ctx.tenant_id) as tx:
        existing = tx.one("select id from whatsapp_accounts where phone_number_id = %s", [body.phone_number_id])
        if not existing and tx.val("select count(*) from whatsapp_accounts") >= ctx.plan["max_whatsapp_numbers"]:
            raise HTTPException(402, f"Your plan allows {ctx.plan['max_whatsapp_numbers']} WhatsApp number(s).")
        enc = encrypt_secret(body.access_token)
        if existing:
            acct = tx.one("update whatsapp_accounts set waba_id = %s, access_token_enc = %s, status = 'unverified' where id = %s returning *",
                          [body.waba_id, enc, existing["id"]])
        else:
            acct = tx.insert("whatsapp_accounts", {"tenant_id": ctx.tenant_id, "phone_number_id": body.phone_number_id,
                                                   "waba_id": body.waba_id, "access_token_enc": enc})
        audit(tx, "whatsapp.connect", actor=ctx.user.id, target=body.phone_number_id, ip=ctx.ip)
    return jsonable(_public(_verify(str(acct["id"]), ctx.tenant_id, body.phone_number_id, body.access_token)))


@router.post("/whatsapp/{acct_id}/verify")
def verify_whatsapp(acct_id: str, ctx: Ctx = Depends(require("manage_integrations"))):
    with tenant_tx(ctx.tenant_id) as tx:
        a = tx.one("select * from whatsapp_accounts where id = %s", [acct_id])
    if not a:
        raise HTTPException(404, "Account not found")
    return jsonable(_public(_verify(acct_id, ctx.tenant_id, a["phone_number_id"], decrypt_secret(a["access_token_enc"]))))


@router.delete("/whatsapp/{acct_id}")
def disconnect_whatsapp(acct_id: str, ctx: Ctx = Depends(require("manage_integrations"))):
    with tenant_tx(ctx.tenant_id) as tx:
        if not tx.one("delete from whatsapp_accounts where id = %s returning id", [acct_id]):
            raise HTTPException(404, "Account not found")
        audit(tx, "whatsapp.disconnect", actor=ctx.user.id, target=acct_id, ip=ctx.ip)
    return {"ok": True}
