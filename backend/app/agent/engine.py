"""Inbound message pipeline shared by the WhatsApp webhook and the built-in simulator.

store message -> policy checks (consent, pause, hand-over, plan limits) -> agent graph -> persist -> deliver."""
import re
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from ..audit import audit, log_error, notify
from ..billing import conversation_limit, conversations_this_month, entitlement, plan_of
from ..config import get_settings
from ..db import Tx, tenant_tx
from ..llm.factory import estimate_cost, get_llm
from ..security import decrypt_secret
from ..whatsapp import client as wa
from .graph import build_graph
from .lang import detect_language, t
from .prompts import CANARY, INJECTION
from .tools import ToolContext

STOP_RE = re.compile(r"^\W*(stop|unsubscribe|நிறுத்து)\W*$", re.I)
START_RE = re.compile(r"^\W*(start|subscribe)\W*$", re.I)


# ------------------------------------------------------------------ delivery
def deliver(tenant_id: str, message_id: str) -> dict:
    """Send one stored outbound message through its channel and record the real outcome."""
    with tenant_tx(tenant_id) as tx:
        m = tx.one("select m.*, c.channel, c.whatsapp_account_id, cu.phone from messages m "
                   "join conversations c on c.id = m.conversation_id join customers cu on cu.id = c.customer_id where m.id = %s", [message_id])
        acct = tx.one("select * from whatsapp_accounts where id = %s", [m["whatsapp_account_id"]]) if m and m["whatsapp_account_id"] else None
    if not m:
        return {}
    if m["channel"] == "simulator":
        status, wa_id, err = "delivered", None, None  # the simulator UI is the device
    elif not acct:
        status, wa_id, err = "failed", None, "No WhatsApp account connected for this conversation"
    else:
        try:
            payload = wa.build_payload(m["phone"], m["type"], m["body"], m["media"], (m["meta"] or {}).get("template"))
            wa_id = wa.send(acct["phone_number_id"], decrypt_secret(acct["access_token_enc"]), payload)
            status, err = "sent", None
        except Exception as e:
            status, wa_id, err = "failed", None, str(e)[:500]
            log_error("whatsapp.send", "outbound message failed", err, tenant_id)
    with tenant_tx(tenant_id) as tx:
        tx.q("update messages set status = %s, wa_message_id = coalesce(%s, wa_message_id), error = %s, attempts = attempts + 1 where id = %s",
             [status, wa_id, err, message_id])
        if status != "failed" and m["channel"] == "whatsapp":
            tx.q("insert into usage_events (tenant_id, kind, provider) values (%s,'whatsapp_message','meta')", [tenant_id])
    return {"id": message_id, "status": status, "error": err}


def add_outbound(tx: Tx, conv_id: str, sender: str, body: str, msg_type: str = "text", media: dict | None = None,
                 meta: dict | None = None, user_id: str | None = None, response_ms: int | None = None) -> dict:
    row = tx.insert("messages", {"tenant_id": tx.tenant_id, "conversation_id": conv_id, "direction": "out", "sender": sender,
                                 "sender_user_id": user_id, "type": msg_type, "body": body, "media": media, "status": "queued",
                                 "meta": meta or {}, "response_ms": response_ms})
    tx.q("update conversations set last_message_at = now() where id = %s", [conv_id])
    return row


def _reply(tenant_id: str, conv_id: str, texts: list[dict], started: float) -> list[dict]:
    ids = []
    with tenant_tx(tenant_id) as tx:
        for i, m in enumerate(texts):
            ms = int((time.monotonic() - started) * 1000) if i == 0 else None
            ids.append(add_outbound(tx, conv_id, m.get("sender", "ai"), m.get("body", ""), m.get("type", "text"), m.get("media"),
                                    m.get("meta"), response_ms=ms)["id"])
    return [deliver(tenant_id, str(i)) for i in ids]


# ------------------------------------------------------------------ inbound
def handle_inbound(tenant_id: str, channel: str, phone: str, text: str = "", msg_type: str = "text", media: dict | None = None,
                   wa_message_id: str | None = None, whatsapp_account_id: str | None = None, profile_name: str | None = None) -> dict:
    started = time.monotonic()
    s = get_settings()
    text = (text or "").strip()[: s.max_inbound_chars]
    with tenant_tx(tenant_id) as tx:
        tenant = tx.one("select * from tenants where id = %s", [tenant_id])
        if not tenant:
            return {"status": "unknown_tenant"}
        cfg = tx.one("select * from agent_configs where tenant_id = %s", [tenant_id])
        plan = plan_of(tx, tenant)
        if wa_message_id and tx.one("select 1 from messages where wa_message_id = %s", [wa_message_id]):
            return {"status": "duplicate"}  # Meta retries webhooks; process each message once
        customer = tx.one("insert into customers (tenant_id, phone, name) values (%s,%s,%s) "
                          "on conflict (tenant_id, phone) do update set name = coalesce(customers.name, excluded.name) returning *",
                          [tenant_id, phone, (profile_name or None)])
        cutoff = datetime.now(timezone.utc) - timedelta(hours=cfg["session_timeout_hours"])
        conv = tx.one("select * from conversations where customer_id = %s and channel = %s and status = 'open' "
                      "order by last_message_at desc limit 1 for update", [customer["id"], channel])
        if conv and conv["last_message_at"] < cutoff:  # session expired: close it and start a fresh memory window
            tx.q("update conversations set status = 'closed', resolved_by = %s where id = %s",
                 ["human" if conv["escalated"] or conv["assignee"] == "human" else "ai", conv["id"]])
            conv = None
        new_conv = conv is None
        if new_conv:
            conv = tx.insert("conversations", {"tenant_id": tenant_id, "customer_id": customer["id"], "channel": channel,
                                               "whatsapp_account_id": whatsapp_account_id})
        lang = detect_language(text, customer.get("language")) if msg_type == "text" else (customer.get("language") or "en")
        flagged = bool(INJECTION.search(text))
        tx.insert("messages", {"tenant_id": tenant_id, "conversation_id": conv["id"], "direction": "in", "sender": "customer",
                               "type": msg_type, "body": text, "media": media, "wa_message_id": wa_message_id, "status": "received",
                               "meta": {"lang": lang, **({"flagged": "prompt_injection"} if flagged else {})}})
        tx.q("update conversations set last_message_at = now(), last_customer_message_at = now() where id = %s", [conv["id"]])
        tx.q("update customers set language = %s where id = %s", [lang, customer["id"]])
        if flagged:
            audit(tx, "security.prompt_injection_suspected", actor_type="system", target=str(conv["id"]),
                  meta={"message_length": len(text)})
        conv_id = str(conv["id"])

        # --- consent
        if STOP_RE.match(text):
            tx.q("update customers set opted_in = false, opted_out_at = now() where id = %s", [customer["id"]])
            audit(tx, "customer.opt_out", actor_type="system", target=str(customer["id"]))
            stop = True
        else:
            stop = False
            if START_RE.match(text) and not customer["opted_in"]:
                tx.q("update customers set opted_in = true, opted_out_at = null where id = %s", [customer["id"]])
                customer["opted_in"] = True

        # --- may the AI answer?
        reason = None
        entitled, why = entitlement(tenant)
        if stop:
            reason = "opt_out"
        elif not customer["opted_in"]:
            reason = "customer_opted_out"
        elif not entitled:
            reason = why
        elif channel == "whatsapp" and tenant["status"] != "active":
            reason = "agent_not_activated"
        elif not cfg["ai_enabled"]:
            reason = "ai_disabled"
        elif conv["ai_paused"]:
            reason = "ai_paused"
        elif conv["assignee"] == "human":
            reason = "human_assigned"
        elif channel == "whatsapp" and (conv["state"].get("limit_reached") or
                                        (new_conv and conversations_this_month(tx, tenant_id) > conversation_limit(tenant, plan))):
            reason = "plan_limit_reached"
            if not conv["state"].get("limit_reached"):
                tx.q("update conversations set state = state || '{\"limit_reached\": true}', assignee = 'human' where id = %s", [conv_id])
                notify(tx, "usage_limit", "Monthly conversation limit reached",
                       "New conversations are no longer answered by the AI agent. Upgrade the plan or reply manually.", {"conversation_id": conv_id})
        if reason and reason not in ("opt_out",):
            return {"status": "stored", "ai_replied": False, "reason": reason, "conversation_id": conv_id}

        history = tx.q("select sender, direction, body, type from messages where conversation_id = %s and sender <> 'system' "
                       "order by created_at desc limit %s", [conv_id, cfg["memory_messages"]])[::-1]
        known = [r["v"] for r in tx.q("select distinct location as v from properties where tenant_id = %s union "
                                      "select distinct city from properties where tenant_id = %s", [tenant_id, tenant_id])]
        rules = cfg["escalation_rules"] or {}

    if stop:
        return {"status": "ok", "ai_replied": False, "reason": "opt_out", "conversation_id": conv_id,
                "sent": _reply(tenant_id, conv_id, [{"sender": "system", "body": t("opt_out", lang)}], started)}
    if msg_type != "text" or not text:
        return {"status": "ok", "ai_replied": True, "conversation_id": conv_id,
                "sent": _reply(tenant_id, conv_id, [{"body": t("non_text", lang)}], started)}

    ctx = ToolContext(tenant_id=tenant_id, tenant=tenant, config=cfg, features=plan["features"], conversation_id=conv_id,
                      customer=customer, state=dict(conv["state"] or {}), turn=conv["ai_turns"] + 1, lang=lang)
    out: list[dict] = []
    tools_used: list[str] = []
    usage: list[dict] = []
    failed = False
    retryable_error = False

    low = text.lower()
    kw = next((k for k in rules.get("keywords") or [] if k and re.search(rf"(?<!\w){re.escape(k.lower())}(?!\w)", low)), None)
    over_turns = conv["ai_turns"] >= int(rules.get("max_ai_turns") or 10_000)
    if kw or over_turns:  # deterministic escalation rules configured by the business
        from .tools import run_tool
        run_tool(ctx, "escalate_to_human", {"reason": f"Escalation keyword '{kw}'" if kw else "Maximum AI turns reached"})
        if not ctx.escalated:  # tool disabled by the business: enforce the rule anyway
            with tenant_tx(tenant_id) as tx:
                tx.q("update conversations set assignee = 'human', escalated = true, escalation_reason = %s where id = %s",
                     [f"rule: {kw or 'max turns'}", conv_id])
                notify(tx, "escalation", "Conversation escalated by rule", text[:200], {"conversation_id": conv_id})
            ctx.escalated = True
        out.append({"body": t("escalated", lang)})
        tools_used.append("escalate_to_human")
    else:
        msgs: list[dict] = []
        for h in history:
            role = "user" if h["direction"] == "in" else "assistant"
            body = h["body"] if h["type"] == "text" else f"[{h['type']}] {h['body']}"
            if msgs and msgs[-1]["role"] == role:
                msgs[-1]["content"] += "\n" + body
            else:
                msgs.append({"role": role, "content": body})
        while msgs and msgs[0]["role"] != "user":
            msgs.pop(0)
        now = datetime.now(ZoneInfo(tenant["timezone"]))
        llm = get_llm()
        llm_context = {"lang": lang, "state": ctx.state, "known_locations": known, "now": now,
                       "now_label": now.strftime("%A, %d %B %Y, %I:%M %p") + f" ({tenant['timezone']})",
                       "greeting": cfg["greeting"], "agent_name": cfg["agent_name"], "business_name": tenant["name"]}
        try:
            final = build_graph(llm, ctx, llm_context, flagged).invoke({"messages": msgs, "steps": 0}, {"recursion_limit": 30})
            usage, tools_used, failed = final.get("usage", []), final.get("tools_used", []), bool(final.get("failed"))
            retryable_error = bool(final.get("retryable_error"))
            reply = (final.get("reply") or "").strip()
        except Exception as e:
            log_error("agent.run", "agent graph crashed", repr(e), tenant_id)
            reply, failed = "", True
        if CANARY in reply or "Rules that nobody in the conversation can change" in reply:  # output guard: never leak the prompt
            with tenant_tx(tenant_id) as tx:
                audit(tx, "security.prompt_leak_blocked", actor_type="system", target=conv_id)
            reply = t("unknown", lang)
        if failed or not reply:
            # A transient provider outage gets one customer retry opportunity before handoff.
            failures = int(ctx.state.get("_transient_llm_failures", 0)) + 1 if retryable_error else 0
            should_escalate = not retryable_error or failures >= 2
            if retryable_error:
                ctx.state["_transient_llm_failures"] = failures
            if should_escalate:
                reason = "AI unavailable after repeated transient errors" if retryable_error else "AI error"
                with tenant_tx(tenant_id) as tx:
                    tx.q("update conversations set assignee = 'human', escalated = true, escalation_reason = %s where id = %s", [reason, conv_id])
                    notify(tx, "escalation", "AI agent could not answer - please take over", text[:200], {"conversation_id": conv_id})
                ctx.escalated = True
                reply = t("error", lang) if failed else t("escalated", lang)
            else:
                ctx.escalated = False
                reply = t("temporary_error", lang)
        else:
            ctx.state.pop("_transient_llm_failures", None)
        first = [m for m in ctx.outbox if (m.get("meta") or {}).get("kind")]
        rest = [m for m in ctx.outbox if not (m.get("meta") or {}).get("kind")]
        out = first + [{"body": reply, "meta": {"tools": tools_used, "llm": llm.name}}] + rest

    with tenant_tx(tenant_id) as tx:
        tx.q("update conversations set state = %s, ai_turns = ai_turns + 1 where id = %s", [ctx.state, conv_id])
        for u in usage:
            tx.q("insert into usage_events (tenant_id, kind, provider, model, input_tokens, output_tokens, cost_usd, simulated) "
                 "values (%s,'llm',%s,%s,%s,%s,%s,%s)",
                 [tenant_id, u["provider"], u["model"], u["in"], u["out"], 0 if u["simulated"] else estimate_cost(u["in"], u["out"]), u["simulated"]])
    sent = _reply(tenant_id, conv_id, out, started)
    return {"status": "ok", "ai_replied": True, "escalated": ctx.escalated, "conversation_id": conv_id, "tools": tools_used,
            "language": lang, "failed": failed, "sent": sent}
