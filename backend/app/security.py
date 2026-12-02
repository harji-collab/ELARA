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
    """Hash the full UTF-8 password without bcrypt's silent 72-byte truncation."""
    raw = pw.encode("utf-8")
    if len(raw) > 1024:
        raise ValueError("Password is too long")
    material = hashlib.sha256(b"elara-password-v1\0" + raw).digest()
    return "$elara-sha256$" + bcrypt.hashpw(material, bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str | None) -> bool:
    if not hashed:
        return False
    try:
        raw = pw.encode("utf-8")
        if len(raw) > 1024:
            return False
        if hashed.startswith("$elara-sha256$"):
            material = hashlib.sha256(b"elara-password-v1\0" + raw).digest()
            return bcrypt.checkpw(material, hashed.removeprefix("$elara-sha256$").encode())
        # Existing accounts retain login compatibility; newly created hashes use the versioned scheme above.
        return bcrypt.checkpw(raw[:72], hashed.encode())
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
        if s.env == "test" or not path.startswith("/api"):
            return await call_next(request)
        is_auth = path.startswith("/api/auth/")
        limit = s.auth_rate_limit_per_minute if is_auth else s.rate_limit_per_minute
        # Forwarded headers are client-controlled unless the proxy chain is explicitly trusted.
        # The ASGI client address is the transport peer; don't let a caller rotate rate-limit buckets.
        ip = request.client.host if request.client else "unknown"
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
        resp.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if get_settings().is_prod:
            resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return resp


class RequestSizeLimitMiddleware:
    """Bound request bodies before FastAPI parses multipart, JSON, or webhook payloads."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope.get("path", "").startswith("/api"):
            await self.app(scope, receive, send)
            return

        settings = get_settings()
        upload_limit = max(1, min(settings.max_upload_mb, 25)) * 1024 * 1024 + 1024 * 1024
        limit = upload_limit if scope["path"] == "/api/kb/upload" else 1024 * 1024
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        length = headers.get(b"content-length")
        if length:
            try:
                if int(length) > limit:
                    await self._reject(scope, receive, send, settings.is_prod)
                    return
            except ValueError:
                await self._reject(scope, receive, send, settings.is_prod)
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise _RequestTooLarge
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _RequestTooLarge:
            await self._reject(scope, receive, send, settings.is_prod)

    @staticmethod
    async def _reject(scope, receive, send, production):
        body = b'{"detail":"Request body is too large"}'
        headers = [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()),
                   (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff"),
                   (b"x-frame-options", b"DENY"), (b"referrer-policy", b"no-referrer")]
        if production:
            headers.append((b"strict-transport-security", b"max-age=31536000; includeSubDomains"))
        await send({"type": "http.response.start", "status": 413, "headers": headers})
        await send({"type": "http.response.body", "body": body})


class _RequestTooLarge(Exception):
    pass
