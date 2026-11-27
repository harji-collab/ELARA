from fastapi import APIRouter, Depends

from ..billing import usage_summary
from ..db import jsonable, tenant_tx
from ..deps import Ctx, tenant_ctx

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

TOPICS = [("Property search", ["search_properties"]), ("Property details & photos", ["get_property_details", "send_property_images"]),
          ("Site visits", ["check_availability", "book_appointment"]), ("Business information", ["get_business_faq"]),
          ("Asked for a person", ["escalate_to_human"])]


@router.get("/overview")
def overview(ctx: Ctx = Depends(tenant_ctx)):
    with tenant_tx(ctx.tenant_id) as tx:
        c = tx.one("""select count(*) as total,
                        count(*) filter (where status = 'open' and last_message_at > now() - interval '24 hours') as active,
                        count(*) filter (where escalated or assignee = 'human') as human,
                        count(*) filter (where channel = 'simulator') as simulator
                      from conversations""")
        answered = tx.val("select count(distinct conversation_id) from messages where sender = 'ai'")
        ai_only = tx.val("select count(*) from conversations c where not (c.escalated or c.assignee = 'human') "
                         "and exists (select 1 from messages m where m.conversation_id = c.id and m.sender = 'ai')")
        resp = tx.val("select avg(response_ms) from messages where sender = 'ai' and response_ms is not null")
        leads = tx.one("select count(*) as total, count(*) filter (where status in ('qualified','site_visit','won')) as qualified from leads")
        appts = tx.val("select count(*) from appointments where status in ('pending_approval','confirmed','completed')")
        customers = tx.val("select count(*) from customers")
        usage = usage_summary(tx, ctx.tenant)
    total = c["total"]
    return jsonable({
        "total_conversations": total, "active_conversations": c["active"], "simulator_conversations": c["simulator"],
        "total_customers": customers, "leads_generated": leads["total"], "qualified_leads": leads["qualified"],
        "appointments_booked": appts,
        "ai_resolution_rate": round(100 * ai_only / answered, 1) if answered else None,
        "human_escalation_rate": round(100 * c["human"] / total, 1) if total else None,
        "avg_response_ms": round(float(resp)) if resp is not None else None,
        "usage": usage})


@router.get("/detail")
def detail(days: int = 30, ctx: Ctx = Depends(tenant_ctx)):
    days = max(7, min(days, 180))
    advanced = ctx.feature("advanced_analytics")
    with tenant_tx(ctx.tenant_id) as tx:
        tz = ctx.tenant["timezone"]
        daily = tx.q("""select to_char(d, 'YYYY-MM-DD') as day,
                          (select count(*) from conversations c where (c.created_at at time zone %(tz)s)::date = d::date) as conversations,
                          (select count(*) from leads l where (l.created_at at time zone %(tz)s)::date = d::date) as leads
                        from generate_series((now() at time zone %(tz)s)::date - %(n)s, (now() at time zone %(tz)s)::date, '1 day') d
                        order by d""", {"tz": tz, "n": days - 1})
        out = {"days": days, "advanced": advanced, "daily": daily}
        if not advanced:
            return jsonable(out)
        out["monthly"] = tx.q("""select to_char(m, 'YYYY-MM') as month,
                                   (select count(*) from conversations c where date_trunc('month', c.created_at at time zone %(tz)s) = m) as conversations,
                                   (select count(*) from leads l where date_trunc('month', l.created_at at time zone %(tz)s) = m) as leads,
                                   (select count(*) from appointments a where a.status <> 'blocked' and date_trunc('month', a.created_at at time zone %(tz)s) = m) as appointments
                                 from generate_series(date_trunc('month', now() at time zone %(tz)s) - interval '5 months',
                                                      date_trunc('month', now() at time zone %(tz)s), '1 month') m order by m""", {"tz": tz})
        out["lead_funnel"] = tx.q("select status, count(*) as count from leads group by status")
        convs = tx.val("select count(*) from conversations")
        leads = tx.one("select count(*) as n, count(*) filter (where status = 'won') as won, "
                       "count(*) filter (where status in ('site_visit','won')) as visits, "
                       "count(distinct conversation_id) as from_conversations from leads")
        out["conversion"] = {"conversations": convs, "leads": leads["n"], "site_visits": leads["visits"], "won": leads["won"],
                             "from_conversations": leads["from_conversations"],
                             "conversation_to_lead_pct": round(100 * leads["from_conversations"] / convs, 1) if convs else None,
                             "lead_to_won_pct": round(100 * leads["won"] / leads["n"], 1) if leads["n"] else None}
        tool_counts = {r["tool"]: r["n"] for r in tx.q(
            "select tool, count(*) as n from tool_executions where status = 'ok' and created_at > now() - make_interval(days => %s) group by tool", [days])}
        out["topics"] = [{"topic": name, "count": sum(tool_counts.get(t, 0) for t in tools)} for name, tools in TOPICS]
        out["common_questions"] = tx.q(
            "select lower(trim(body)) as question, count(*) as count from messages where sender = 'customer' and type = 'text' "
            "and length(body) between 8 and 160 and created_at > now() - make_interval(days => %s) "
            "group by 1 order by count desc, question limit 8", [days])
        out["top_properties"] = tx.q("select code, name, location, request_count from properties where request_count > 0 "
                                     "order by request_count desc limit 8")
        res = tx.one("select count(*) filter (where resolved_by = 'ai' or (resolved_by is null and not escalated and assignee = 'ai')) as ai, "
                     "count(*) filter (where resolved_by = 'human' or (resolved_by is null and (escalated or assignee = 'human'))) as human from conversations")
        out["resolution"] = res
        out["usage_daily"] = tx.q(
            "select to_char((created_at at time zone %s)::date, 'YYYY-MM-DD') as day, sum(input_tokens + output_tokens) as tokens, "
            "sum(cost_usd) as cost_usd, count(*) filter (where kind = 'llm') as llm_calls from usage_events "
            "where created_at > now() - make_interval(days => %s) group by 1 order by 1", [tz, days])
        out["usage_by_provider"] = tx.q(
            "select provider, coalesce(model,'') as model, kind, bool_or(simulated) as simulated, count(*) as calls, "
            "sum(input_tokens) as input_tokens, sum(output_tokens) as output_tokens, sum(cost_usd) as cost_usd from usage_events "
            "where created_at > now() - make_interval(days => %s) group by 1,2,3 order by calls desc", [days])
    return jsonable(out)
