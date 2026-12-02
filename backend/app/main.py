import asyncio
import logging
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .audit import log_error
from .config import get_settings
from .db import close_pool, system_tx
from .maintenance import run_retention
from .routers import admin, analytics, auth, billing, conversations, crm, integrations, kb, simulator, tenant
from .security import RateLimitMiddleware, RequestSizeLimitMiddleware, SecurityHeadersMiddleware
from .whatsapp import webhook

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("tnai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = get_settings()
    problems = s.validate_for_production()
    if problems:
        raise RuntimeError("Refusing to start with unsafe production config: " + "; ".join(problems))
    log.info("ELARA Agent starting: env=%s auth=%s llm=%s", s.env, s.auth_mode, s.active_llm)

    async def retention_loop():
        while True:
            await asyncio.sleep(24 * 3600)
            await run_in_threadpool(run_retention)

    task = asyncio.create_task(retention_loop()) if s.env != "test" else None
    yield
    if task:
        task.cancel()
    close_pool()


s = get_settings()
app = FastAPI(title="ELARA Agent API", version="1.0.0", lifespan=lifespan,
              description="Multi-tenant AI customer-support platform. Interactive docs: /docs",
              docs_url="/docs" if not s.is_prod else None, redoc_url=None, openapi_url="/openapi.json" if not s.is_prod else None)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestSizeLimitMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "X-Tenant-ID"])

for r in (auth, tenant, conversations, crm, kb, analytics, integrations, simulator, billing, admin, webhook):
    app.include_router(r.router)


@app.exception_handler(psycopg.errors.DataError)
async def bad_value(request: Request, exc: Exception):
    return JSONResponse({"detail": "Not found or invalid identifier"}, status_code=404)  # e.g. malformed UUID in a path


@app.exception_handler(psycopg.errors.InsufficientPrivilege)
async def rls_denied(request: Request, exc: Exception):
    log_error("security", "database privilege check blocked a request", f"{request.method} {request.url.path}")
    return JSONResponse({"detail": "Not allowed"}, status_code=403)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log_error("api", f"{request.method} {request.url.path} failed", repr(exc))
    return JSONResponse({"detail": "Something went wrong on our side. The error has been logged."}, status_code=500)


@app.get("/api/health", tags=["system"])
def health():
    try:
        with system_tx() as tx:
            tx.val("select 1")
        return {"status": "ok", "database": "connected"}
    except Exception:
        return JSONResponse({"status": "degraded", "database": "unreachable"}, status_code=503)


@app.post("/api/internal/retention/run", tags=["system"])
def retention(x_cron_secret: str | None = Header(None)):
    secret = get_settings().cron_secret
    if not secret or x_cron_secret != secret:
        raise HTTPException(403, "Forbidden")
    return run_retention()
