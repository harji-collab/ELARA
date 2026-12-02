"""Authentication and authorization dependencies.

The tenant a request acts on comes from the X-Tenant-ID header, but it is only honoured after
checking the authenticated user's membership row. Every tenant query then runs inside tenant_tx,
so RLS is a second, independent barrier."""
from dataclasses import dataclass
from uuid import UUID

import httpx
from fastapi import Depends, Header, HTTPException, Request

from .config import get_settings
from .db import system_tx
from .security import decode_token

ROLES = ("owner", "admin", "agent_manager", "support_staff")
CAPS = {
    "view": set(ROLES),
    "handle": set(ROLES),                                # conversations, leads, appointments
    "manage_agent": {"owner", "admin", "agent_manager"},  # AI config, knowledge base, properties
    "manage_integrations": {"owner", "admin"},
    "manage_team": {"owner", "admin"},
    "manage_data": {"owner", "admin"},                   # retention, customer deletion
    "manage_billing": {"owner"},
    "approve_support": {"owner"},
}


@dataclass
class User:
    id: str
    email: str
    full_name: str
    is_platform_admin: bool


@dataclass
class Ctx:
    user: User
    tenant_id: str
    role: str
    tenant: dict
    ip: str | None = None
    plan: dict | None = None

    def feature(self, name: str) -> bool:
        return bool(((self.plan or {}).get("features") or {}).get(name))

    def can(self, cap: str) -> bool:
        return self.role in CAPS[cap]


def current_user(authorization: str | None = Header(None)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Not authenticated")
    access_token = authorization[7:].strip()
    claims = decode_token(access_token)
    s = get_settings()
    if s.auth_mode == "supabase":
        subject = claims.get("sub")
        try:
            subject = str(UUID(str(subject)))
        except (TypeError, ValueError):
            raise HTTPException(401, "Invalid token subject")
        with system_tx() as tx:
            row = tx.one("select * from users where id = %s", [subject])
        if not row:
            identity = _verified_supabase_identity(access_token, claims)
            email = identity["email"].lower()
            with system_tx() as tx:
                row = tx.one("select * from users where email = %s", [email])
                if not row:
                    meta = claims.get("user_metadata") or {}
                    row = tx.one("insert into users (id, email, full_name) values (%s,%s,%s) "
                                 "on conflict (email) do nothing returning *",
                                 [subject, email, str(meta.get("full_name") or "")[:120]])
                    if not row:  # A concurrent first login may have inserted the same verified account.
                        row = tx.one("select * from users where email = %s", [email])
    else:
        with system_tx() as tx:
            row = tx.one("select * from users where id = %s", [claims.get("sub")])
    if not row:
        raise HTTPException(401, "Account no longer exists")
    with system_tx() as tx:
        is_admin = tx.one("select 1 from platform_admins where user_id = %s", [row["id"]]) is not None
    return User(str(row["id"]), row["email"], row["full_name"], is_admin)


def _verified_supabase_identity(access_token: str, claims: dict) -> dict:
    """Require Supabase itself to confirm both subject and email before linking by email."""
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_anon_key:
        raise HTTPException(503, "Verified account linking is not configured")
    try:
        response = httpx.get(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={"apikey": settings.supabase_anon_key, "Authorization": f"Bearer {access_token}"},
            timeout=5,
            follow_redirects=False,
        )
        identity = response.json() if response.status_code == 200 else {}
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Could not verify the external account")
    if not isinstance(identity, dict):
        raise HTTPException(401, "A verified account is required")
    email = str(identity.get("email") or "").lower()
    if (str(identity.get("id") or "") != str(claims.get("sub") or "")
            or not email
            or email != str(claims.get("email") or "").lower()
            or not identity.get("email_confirmed_at")):
        raise HTTPException(401, "A verified account is required")
    return identity


def tenant_ctx(request: Request, user: User = Depends(current_user),
               x_tenant_id: str | None = Header(None)) -> Ctx:
    if not x_tenant_id:
        raise HTTPException(400, "X-Tenant-ID header is required")
    try:
        tid = str(UUID(x_tenant_id))
    except ValueError:
        raise HTTPException(400, "Invalid tenant id")
    with system_tx() as tx:
        row = tx.one("select m.role, to_jsonb(t.*) as tenant, to_jsonb(p.*) as plan from memberships m "
                     "join tenants t on t.id = m.tenant_id join plans p on p.id = t.plan_id "
                     "where m.tenant_id = %s and m.user_id = %s", [tid, user.id])
    if not row:
        # Same answer whether the tenant does not exist or the user is not a member.
        raise HTTPException(403, "You do not have access to this business")
    tenant = row["tenant"]
    if tenant["status"] == "suspended" and request.method != "GET":
        raise HTTPException(403, "This business account is suspended. Contact support.")
    return Ctx(user, tid, row["role"], tenant, request.client.host if request.client else None, row["plan"])


def require(cap: str):
    def dep(ctx: Ctx = Depends(tenant_ctx)) -> Ctx:
        if not ctx.can(cap):
            raise HTTPException(403, "Your role does not allow this action")
        return ctx
    return dep


def platform_admin(user: User = Depends(current_user)) -> User:
    if not user.is_platform_admin:
        raise HTTPException(403, "Platform administrator access required")
    return user


def require_feature(name: str, cap: str = "view"):
    def dep(ctx: Ctx = Depends(require(cap))) -> Ctx:
        if not ctx.feature(name):
            raise HTTPException(402, f"Your current plan does not include this feature ({name.replace('_', ' ')}). Upgrade to use it.")
        return ctx
    return dep
