import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field

from ..audit import audit
from ..config import get_settings
from ..db import jsonable, system_tx
from ..deps import User, current_user
from ..security import create_token, hash_password, verify_password

router = APIRouter(prefix="/api", tags=["auth"])
INDUSTRIES = ["real_estate", "automobile", "travel", "education", "clinic", "retail"]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=1, max_length=120)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(..., max_length=128)


class TenantIn(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    industry: str = Field("real_estate")


def _local_only():
    if get_settings().auth_mode != "local":
        raise HTTPException(404, "Password auth is handled by Supabase Auth in this deployment")


@router.get("/auth/config")
def auth_config():
    s = get_settings()
    return {"auth_mode": s.auth_mode, "env": s.env}


@router.post("/auth/register")
def register(body: RegisterIn):
    _local_only()
    with system_tx() as tx:
        if tx.one("select 1 from users where email = %s", [body.email.lower()]):
            raise HTTPException(409, "An account with this email already exists")
        u = tx.one("insert into users (email, password_hash, full_name) values (%s,%s,%s) returning id, email",
                   [body.email.lower(), hash_password(body.password), body.full_name.strip()])
        audit(tx, "auth.register", actor=str(u["id"]))
    return {"access_token": create_token(str(u["id"]), u["email"])}


@router.post("/auth/login")
def login(body: LoginIn, request: Request):
    _local_only()
    with system_tx() as tx:
        u = tx.one("select id, email, password_hash from users where email = %s", [body.email.lower()])
        ok = verify_password(body.password, u["password_hash"] if u else None)
        if ok and u and not u["password_hash"].startswith("$elara-sha256$"):
            # Migrate pre-versioned bcrypt hashes after a successful legacy login.
            tx.q("update users set password_hash = %s where id = %s", [hash_password(body.password), u["id"]])
        audit(tx, "auth.login" if ok else "auth.login_failed", actor=str(u["id"]) if u and ok else None,
              meta={} if ok else {"email": body.email.lower()}, ip=request.client.host if request.client else None)
    if not ok:
        raise HTTPException(401, "Incorrect email or password")
    return {"access_token": create_token(str(u["id"]), u["email"])}


@router.get("/me")
def me(user: User = Depends(current_user)):
    with system_tx() as tx:
        rows = tx.q("select t.id, t.name, t.slug, t.industry, t.status, t.onboarding_step, m.role from memberships m "
                    "join tenants t on t.id = m.tenant_id where m.user_id = %s order by t.created_at", [user.id])
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "is_platform_admin": user.is_platform_admin,
            "tenants": jsonable(rows)}


@router.post("/tenants")
def create_tenant(body: TenantIn, user: User = Depends(current_user)):
    if body.industry not in INDUSTRIES:
        raise HTTPException(422, "Unknown industry")
    base = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:40] or "business"
    with system_tx() as tx:
        if tx.val("select count(*) from memberships where user_id = %s and role = 'owner'", [user.id]) >= 5:
            raise HTTPException(429, "You have reached the maximum number of businesses for one account")
        slug, n = base, 1
        while tx.one("select 1 from tenants where slug = %s", [slug]):
            n += 1
            slug = f"{base}-{n}"
        t = tx.one("insert into tenants (name, slug, industry, trial_ends_at) values (%s,%s,%s,%s) returning *",
                   [body.name.strip(), slug, body.industry, datetime.now(timezone.utc) + timedelta(days=14)])
        tx.q("insert into memberships (tenant_id, user_id, role) values (%s,%s,'owner')", [t["id"], user.id])
        tx.q("insert into agent_configs (tenant_id, business_description) values (%s, '')", [t["id"]])
        audit(tx, "tenant.create", tenant_id=str(t["id"]), actor=user.id)
    return jsonable(t)


@router.get("/public/plans")
def public_plans():
    with system_tx() as tx:
        return jsonable(tx.q("select id, name, price_inr, monthly_conversation_limit, max_staff, max_whatsapp_numbers, max_documents, features "
                             "from plans where active order by sort"))
