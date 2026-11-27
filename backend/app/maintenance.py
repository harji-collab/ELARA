"""Data-retention job. Run daily (the app schedules it in-process; POST /api/internal/retention/run is
provided for an external cron when several instances are deployed)."""
from .audit import log_error
from .db import system_tx


def run_retention() -> dict:
    out = {"conversations": 0, "customers": 0, "logs": 0}
    try:
        with system_tx() as tx:
            out["conversations"] = len(tx.q(
                "delete from conversations c using tenants t where t.id = c.tenant_id "
                "and c.last_message_at < now() - make_interval(days => t.data_retention_days) returning c.id"))
            # customers with nothing left (no conversations, leads or appointments) are personal data we no longer need
            out["customers"] = len(tx.q(
                "delete from customers cu using tenants t where t.id = cu.tenant_id "
                "and cu.created_at < now() - make_interval(days => t.data_retention_days) "
                "and not exists (select 1 from conversations c where c.customer_id = cu.id) "
                "and not exists (select 1 from leads l where l.customer_id = cu.id and l.status not in ('won','lost')) "
                "and not exists (select 1 from appointments a where a.customer_id = cu.id and a.starts_at > now()) returning cu.id"))
            out["logs"] = len(tx.q("delete from tool_executions where created_at < now() - interval '90 days' returning id")) + \
                len(tx.q("delete from error_logs where created_at < now() - interval '90 days' returning id"))
            tx.q("insert into audit_logs (actor_type, action, meta) values ('system','retention.run',%s)", [out])
    except Exception as e:
        log_error("retention", "retention job failed", repr(e))
    return out
