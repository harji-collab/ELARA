import logging

from .db import Tx, system_tx

log = logging.getLogger("tnai")


def audit(tx: Tx, action: str, *, tenant_id: str | None = None, actor: str | None = None,
          actor_type: str = "user", target: str | None = None, meta: dict | None = None, ip: str | None = None) -> None:
    tx.q("insert into audit_logs (tenant_id, actor_user_id, actor_type, action, target, meta, ip) "
         "values (%s,%s,%s,%s,%s,%s,%s)",
         [tenant_id or tx.tenant_id, actor, actor_type, action, target, meta or {}, ip])


def notify(tx: Tx, kind: str, title: str, body: str = "", data: dict | None = None) -> None:
    tx.q("insert into notifications (tenant_id, kind, title, body, data) values (%s,%s,%s,%s,%s)",
         [tx.tenant_id, kind, title, body, data or {}])


def log_error(source: str, message: str, detail: str | None = None, tenant_id: str | None = None) -> None:
    """Persist an operational error for the super-admin error monitor. Never raises."""
    log.error("%s: %s %s", source, message, detail or "")
    try:
        with system_tx() as tx:
            tx.q("insert into error_logs (tenant_id, source, message, detail) values (%s,%s,%s,%s)",
                 [tenant_id, source, message[:500], (detail or "")[:4000]])
    except Exception:  # pragma: no cover
        log.exception("failed to persist error log")
