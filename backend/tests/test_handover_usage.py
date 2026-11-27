import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

from app.agent.engine import handle_inbound
from app.db import system_tx, tenant_tx
from app.maintenance import run_retention

from .conftest import make_business, set_tenant


# ------------------------------------------------------------------ human hand-over
def test_customer_request_escalates_and_ai_goes_quiet(biz):
    phone = "+919876520001"
    data = biz.say("I want to talk to a real person please", phone=phone)
    assert data["result"]["escalated"] and "connecting you with our team" in data["messages"][-1]["body"]
    conv = biz.get(f"/api/conversations/{data['conversation']['id']}").json()["conversation"]
    assert conv["assignee"] == "human" and conv["escalated"]
    assert any(n["kind"] == "escalation" for n in biz.get("/api/notifications").json())
    quiet = biz.say("2 BHK in Velachery?", phone=phone)
    assert quiet["result"]["ai_replied"] is False and quiet["result"]["reason"] == "human_assigned"
    assert quiet["messages"][-1]["sender"] == "customer"


def test_staff_takeover_reply_and_release(biz):
    phone = "+919876520002"
    conv_id = biz.say("hello", phone=phone)["conversation"]["id"]
    assert biz.post(f"/api/conversations/{conv_id}/action", {"action": "takeover"}).json()["assignee"] == "human"
    assert biz.say("anyone there?", phone=phone)["result"]["ai_replied"] is False
    r = biz.post(f"/api/conversations/{conv_id}/messages", {"body": "Hi, this is Karthik from sales."})
    assert r.status_code == 200 and r.json()["status"] == "delivered"
    last = biz.get(f"/api/conversations/{conv_id}").json()["messages"][-1]
    assert last["sender"] == "staff" and last["staff_name"] == "Test User"
    assert biz.post(f"/api/conversations/{conv_id}/action", {"action": "release"}).json()["assignee"] == "ai"
    assert biz.say("2 BHK in Velachery under 50 lakhs", phone=phone)["result"]["ai_replied"] is True


def test_pause_ai_for_one_customer(biz):
    phone = "+919876520003"
    conv_id = biz.say("hello", phone=phone)["conversation"]["id"]
    biz.post(f"/api/conversations/{conv_id}/action", {"action": "pause"})
    assert biz.say("hello again", phone=phone)["result"]["reason"] == "ai_paused"
    assert biz.say("hello", phone="+919876520004")["result"]["ai_replied"] is True      # other customers unaffected
    biz.post(f"/api/conversations/{conv_id}/action", {"action": "resume"})
    assert biz.say("hello again", phone=phone)["result"]["ai_replied"] is True


def test_escalation_keywords_and_global_switch(biz):
    assert biz.put("/api/agent-config", {"escalation_rules": {"keywords": ["refund", "legal notice"], "max_ai_turns": 30}}).status_code == 200
    data = biz.say("I need a refund for my booking advance", phone="+919876520005")
    assert data["result"]["escalated"] and data["conversation"]["escalation_reason"].startswith("Escalation keyword")
    biz.put("/api/agent-config", {"ai_enabled": False})
    assert biz.say("hello", phone="+919876520006")["result"]["reason"] == "ai_disabled"
    biz.put("/api/agent-config", {"ai_enabled": True})


def test_booking_approval_workflow(client):
    acc = make_business(client, "Approval Realty")
    acc.put("/api/agent-config", {"require_booking_approval": True})
    phone = "+919876520007"
    for text in ("My name is Lakshmi", "site visit tomorrow", "10 am", "Lakshmi", "yes"):
        last = acc.reply(text, phone=phone)
    assert "Our team will confirm" in last
    appt = [a for a in acc.get("/api/appointments").json() if a["customer_phone"] == phone][0]
    assert appt["status"] == "pending_approval"
    r = acc.patch(f"/api/appointments/{appt['id']}", {"status": "confirmed"})
    assert r.status_code == 200 and r.json()["customer_notification"]["status"] == "delivered"
    assert "Site visit confirmed" in acc.c.get("/api/simulator/conversation", headers=acc.h, params={"phone": phone}).json()["messages"][-1]["body"]
    assert acc.patch(f"/api/appointments/{appt['id']}", {"status": "cancelled"}).status_code == 200
    assert acc.patch(f"/api/appointments/{appt['id']}", {"status": "confirmed"}).status_code == 409


def test_manual_appointments_and_slot_conflicts(biz):
    day = (datetime.now(timezone.utc) + timedelta(days=3)).date()
    while day.weekday() == 6:
        day += timedelta(days=1)
    slots = biz.get("/api/appointments/slots", params={"day": day.isoformat()}).json()["slots"]
    assert slots
    body = {"starts_at": slots[0], "customer_name": "Walk-in", "customer_phone": "+919876520008"}
    assert biz.post("/api/appointments", body).status_code == 200
    assert biz.post("/api/appointments", body).status_code == 409                       # double booking refused
    assert biz.post("/api/appointments/block", {"starts_at": slots[1]}).status_code == 200
    remaining = biz.get("/api/appointments/slots", params={"day": day.isoformat()}).json()["slots"]
    assert slots[0] not in remaining and slots[1] not in remaining
    assert biz.post("/api/appointments", {**body, "starts_at": f"{day.isoformat()}T03:00:00+05:30"}).status_code == 409   # outside hours


# ------------------------------------------------------------------ subscriptions & usage limits
def wa_inbound(acc, n, text="hello"):
    return handle_inbound(acc.tenant_id, "whatsapp", f"+9198220000{n:02d}", text)


def test_monthly_conversation_limit_stops_ai_and_notifies(client, root):
    acc = make_business(client, "Limited Realty")
    assert root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"usage_limit_override": 2}).status_code == 200
    assert wa_inbound(acc, 1)["ai_replied"] and wa_inbound(acc, 2)["ai_replied"]
    assert wa_inbound(acc, 1, "one more question")["ai_replied"]                        # existing conversation keeps working
    third = wa_inbound(acc, 3)
    assert third["ai_replied"] is False and third["reason"] == "plan_limit_reached"
    assert wa_inbound(acc, 3, "hello??")["reason"] in ("plan_limit_reached", "human_assigned")
    usage = acc.get("/api/billing").json()["usage"]
    assert usage["conversations_used"] == 3 and usage["conversation_limit"] == 2 and usage["limit_reached"]
    assert [n for n in acc.get("/api/notifications").json() if n["kind"] == "usage_limit"]
    assert acc.say("simulator still works for testing")["result"]["ai_replied"]          # simulator is not metered
    root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"usage_limit_override": 100})
    assert wa_inbound(acc, 4)["ai_replied"]


def test_plan_feature_gating(client, root):
    acc = make_business(client, "Starter Realty")
    assert root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"plan_id": "starter"}).status_code == 200
    assert acc.get("/api/leads").status_code == 402 and acc.get("/api/appointments").status_code == 402
    assert acc.c.post("/api/kb/upload", headers=acc.h, files={"file": ("a.txt", b"some long enough text for a document", "text/plain")}).status_code == 402
    assert acc.post("/api/kb/faqs", {"question": "Are FAQs allowed on Starter?", "answer": "Yes."}).status_code == 200
    assert "P-1001" in acc.reply("2 BHK in Velachery under 50 lakhs")                     # basic agent still searches
    assert "our team can help" in acc.reply("I want to book a site visit tomorrow")       # appointments not in plan: no fake booking
    with tenant_tx(acc.tenant_id) as tx:
        assert tx.val("select count(*) from leads") == 0 and tx.val("select count(*) from appointments") == 0
    acc.post("/api/team", {"email": "s1@example.com", "role": "support_staff", "password": "password123"})
    r = acc.post("/api/team", {"email": "s2@example.com", "role": "support_staff", "password": "password123"})
    assert r.status_code == 402                                                           # Starter: 2 team members


def test_expired_trial_and_suspension(client, root):
    acc = make_business(client, "Lapsed Realty")
    set_tenant(acc.tenant_id, trial_ends_at=datetime.now(timezone.utc) - timedelta(days=1))
    assert acc.say("hello")["result"]["reason"] == "trial_expired"
    assert root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"subscription_status": "active"}).status_code == 200
    assert acc.say("hello")["result"]["ai_replied"]
    assert root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"status": "suspended"}).status_code == 422   # reason required
    assert root.patch(f"/api/admin/tenants/{acc.tenant_id}", {"status": "suspended", "suspended_reason": "Policy violation"}).status_code == 200
    assert acc.post("/api/simulator/message", {"text": "hi"}).status_code == 403
    assert acc.get("/api/tenant").json()["tenant"]["status"] == "suspended"               # owner can still see why
    assert handle_inbound(acc.tenant_id, "whatsapp", "+919822000099", "hi")["reason"] == "account_suspended"
    assert "admin.tenant_update" in [a["action"] for a in root.get("/api/admin/audit-logs").json()]


def test_usage_metering_and_cost_labelling(biz):
    biz.say("2 BHK in Velachery", phone="+919876520010")
    usage = biz.get("/api/billing").json()["usage"]
    assert usage["llm_calls"] > 0 and usage["includes_simulated_usage"] is True and usage["estimated_ai_cost_usd"] == 0
    detail = biz.get("/api/analytics/detail").json()
    assert detail["usage_by_provider"][0]["simulated"] is True and len(detail["daily"]) == 30
    ov = biz.get("/api/analytics/overview").json()
    assert ov["total_conversations"] > 0 and ov["avg_response_ms"] is not None


def test_razorpay_optional_and_webhook_signature(client, biz):
    assert biz.get("/api/billing").json()["payments"]["razorpay_configured"] is False
    assert biz.post("/api/billing/subscribe", {"plan_id": "business"}).status_code == 409   # no fake checkout
    set_tenant(biz.tenant_id, razorpay_subscription_id="sub_TEST123")
    raw = json.dumps({"event": "subscription.activated", "payload": {"subscription": {"entity": {"id": "sub_TEST123", "status": "active", "notes": {"plan": "business"}}}}}).encode()
    bad = client.post("/api/webhooks/razorpay", content=raw, headers={"X-Razorpay-Signature": "forged"})
    assert bad.status_code == 401
    sig = hmac.new(b"rzp-secret", raw, hashlib.sha256).hexdigest()
    ok = client.post("/api/webhooks/razorpay", content=raw, headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_1"})
    assert ok.status_code == 200
    t = biz.get("/api/tenant").json()["tenant"]
    assert t["subscription_status"] == "active" and t["plan_id"] == "business"
    assert client.post("/api/webhooks/razorpay", content=raw, headers={"X-Razorpay-Signature": sig, "X-Razorpay-Event-Id": "evt_1"}).json().get("duplicate")


# ------------------------------------------------------------------ privacy
def test_customer_export_delete_and_retention(client):
    acc = make_business(client, "Privacy Realty")
    phone = "+919876520011"
    acc.say("I want to buy a 2 BHK in Velachery under 50 lakhs", phone=phone)
    conv = acc.get("/api/conversations").json()[0]
    export = acc.get(f"/api/customers/{conv['customer_id']}/export").json()
    assert export["customer"]["phone"] == phone and export["messages"] and export["leads"]
    assert acc.delete(f"/api/customers/{conv['customer_id']}").status_code == 200
    with tenant_tx(acc.tenant_id) as tx:
        assert tx.val("select count(*) from messages") == 0 and tx.val("select count(*) from leads") == 0
    acc.say("hello", phone="+919876520012")
    assert acc.patch("/api/tenant", {"data_retention_days": 30}).status_code == 200
    with system_tx() as tx:
        tx.q("update conversations set last_message_at = now() - interval '40 days' where tenant_id = %s", [acc.tenant_id])
        tx.q("update customers set created_at = now() - interval '40 days' where tenant_id = %s", [acc.tenant_id])
    assert run_retention()["conversations"] >= 1
    with tenant_tx(acc.tenant_id) as tx:
        assert tx.val("select count(*) from conversations") == 0 and tx.val("select count(*) from customers") == 0
    assert client.post("/api/internal/retention/run").status_code == 403
    assert client.post("/api/internal/retention/run", headers={"X-Cron-Secret": "cron"}).status_code == 200


def test_admin_dashboards(root, biz):
    ov = root.get("/api/admin/overview").json()
    assert ov["businesses"]["total"] >= 2 and len(ov["daily"]) == 30
    health = root.get("/api/admin/health").json()
    assert health["database"]["status"] == "connected" and health["row_level_security"]["ok"] and health["llm"]["simulated"]
    assert root.get("/api/admin/plans").json()[0]["id"] == "starter"
    assert root.patch("/api/admin/plans/starter", {"monthly_conversation_limit": 600}).json()["monthly_conversation_limit"] == 600
    assert root.get("/api/admin/errors").status_code == 200
