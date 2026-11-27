import base64
import hashlib
import hmac
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from .config import get_settings


# ------------------------------------------------------------------ passwords & tokens
def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        return bcrypt.checkpw(pw.encode()[:72], hashed.encode())
    except ValueError:
        return False


def create_token(user_id: str, email: str) -> str:
    s = get_settings()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": user_id, "email": email, "iat": now, "exp": now + timedelta(minutes=s.jwt_ttl_minutes),
                       "iss": "tnai-local"}, s.jwt_secret, algorithm="HS256")


_jwks_client = None


def decode_token(token: str) -> dict:
    """Returns verified claims or raises 401. Supports local HS256 and Supabase (JWKS or legacy secret)."""
    global _jwks_client
    s = get_settings()
    try:
        if s.auth_mode == "supabase":
            if s.supabase_jwt_secret:
                return jwt.decode(token, s.supabase_jwt_secret, algorithms=["HS256"], audience="authenticated")
            if _jwks_client is None:
                _jwks_client = jwt.PyJWKClient(f"{s.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json", cache_keys=True)
            key = _jwks_client.get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=["ES256", "RS256"], audience="authenticated")
        return jwt.decode(token, s.jwt_secret, algorithms=["HS256"], issuer="tnai-local")
    except Exception:
        raise HTTPException(401, "Invalid or expired session")


# ------------------------------------------------------------------ secrets at rest
def _fernet() -> Fernet:
    s = get_settings()
    if s.encryption_key:
        return Fernet(s.encryption_key.encode())
    if s.is_prod:
        raise RuntimeError("ENCRYPTION_KEY is required in production")
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(s.jwt_secret.encode()).digest()))  # dev fallback


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        raise RuntimeError("Stored credential cannot be decrypted (ENCRYPTION_KEY changed?)")


def mask(value: str) -> str:
    return "•" * 8 + value[-4:] if len(value) > 8 else "•" * 8


# ------------------------------------------------------------------ webhook signatures
def verify_hmac_sha256(secret: str, body: bytes, signature: str | None, prefix: str = "") -> bool:
    if not secret or not signature:
        return False
    expected = prefix + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


# ------------------------------------------------------------------ rate limiting
class RateLimitMiddleware(BaseHTTPMiddleware):
    """In-memory sliding window per client IP. Good for a single instance; put Redis or the
    platform's edge rate limiting in front when running several backend instances."""

    def __init__(self, app):
        super().__init__(app)
        self.hits: dict[str, deque] = defaultdict(deque)
        self.lock = Lock()

    async def dispatch(self, request: Request, call_next):
        s = get_settings()
        path = request.url.path
        if s.env == "test" or not path.startswith("/api") or path.startswith("/api/webhooks"):
            return await call_next(request)
        is_auth = path.startswith("/api/auth/")
        limit = s.auth_rate_limit_per_minute if is_auth else s.rate_limit_per_minute
        ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
              or (request.client.host if request.client else "unknown"))
        key = f"{ip}:{'auth' if is_auth else 'api'}"
        now = time.monotonic()
        with self.lock:
            dq = self.hits[key]
            while dq and now - dq[0] > 60:
                dq.popleft()
            if len(dq) >= limit:
                return JSONResponse({"detail": "Too many requests. Please slow down."}, status_code=429,
                                    headers={"Retry-After": "30"})
            dq.append(now)
            if len(self.hits) > 50_000:
                self.hits.clear()
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "no-referrer")
        resp.headers.setdefault("Cache-Control", "no-store")
        return resp
