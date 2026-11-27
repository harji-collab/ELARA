import hashlib
import hmac
import json
import uuid

import httpx
import pytest

from app.db import system_tx, tenant_tx
from app.whatsapp import client as wa

from .conftest import make_business


class FakeMeta:
    """Stands in for graph.facebook.com so the real client code (payloads, retries, error handling) is exercised."""

    def __init__(self):
        self.sent, self.fail_next, self.fail_status = [], 0, 500

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Bearer EAAG-test-token")
        if request.method == "GET":
            if "message_templates" in request.url.path:
                return httpx.Response(200, json={"data": [{"name": "visit_reminder", "status": "APPROVED", "language": "en", "category": "UTILITY"}]})
            return httpx.Response(200, json={"display_phone_number": "+91 90000 11111", "verified_name": "Test Realty", "id": "1"})
        if self.fail_next > 0:
            self.fail_next -= 1
            return httpx.Response(self.fail_status, json={"error": {"message": "simulated failure", "code": 131000}})
        body = json.loads(request.content)
        self.sent.append(body)
        return httpx.Response(200, json={"messages": [{"id": f"wamid.OUT{uuid.uuid4().hex[:10]}"}]})


@pytest.fixture(scope="module")
def meta():
    fake = FakeMeta()
    wa.set_http(httpx.Client(transport=httpx.MockTransport(fake.handler)))
    yield fake
    wa.set_http(None)


@pytest.fixture(scope="module")
def wbiz(client, meta):
    acc = make_business(client, "WhatsApp Realty")
    acc.pnid = str(uuid.uuid4().int)[:15]
    r = acc.post("/api/integrations/whatsapp", {"phone_number_id": acc.pnid, "waba_id": "1029384756", "access_token": "EAAG-test-token-" + "x" * 30})
    assert r.status_code == 200 and r.json()["status"] == "connected", r.text
    return acc


def signed(client, payload: dict, secret="app-secret"):
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/webhooks/whatsapp", content=raw, headers={"X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def inbound(pnid, frm, text=None, msg_id=None, kind="text", extra=None):
    msg = {"from": frm, "id": msg_id or f"wamid.IN{uuid.uuid4().hex}", "timestamp": "1790000000", "type": kind}
    msg.update({"text": {"body": text}} if kind == "text" else extra or {})
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "metadata": {"display_phone_number": "919000011111", "phone_number_id": pnid},
        "contacts": [{"profile": {"name": "Ravi"}, "wa_id": frm}], "messages": [msg]}}]}]}


def status_event(pnid, wamid, status, errors=None):
    st = {"id": wamid, "status": status, "timestamp": "1790000001", "recipient_id": "919812300001"}
    if errors:
        st["errors"] = errors
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp", "metadata": {"phone_number_id": pnid}, "statuses": [st]}}]}]}


def conv_for(acc, phone):
    convs = [c for c in acc.get("/api/conversations?channel=whatsapp").json() if c["customer_phone"] == phone]
    return acc.get(f"/api/conversations/{convs[0]['id']}").json() if convs else None


def test_webhook_verification_handshake(client):
    ok = client.get("/api/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "1158201444"})
    assert ok.status_code == 200 and ok.text == "1158201444"
    assert client.get("/api/webhooks/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "wrong", "hub.challenge": "1"}).status_code == 403


def test_webhook_rejects_bad_or_missing_signature(client, wbiz):
    payload = inbound(wbiz.pnid, "919812300000", "hello")
    assert signed(client, payload, secret="attacker").status_code == 401
    assert client.post("/api/webhooks/whatsapp", json=payload).status_code == 401
    assert conv_for(wbiz, "+919812300000") is None


def test_token_is_encrypted_at_rest_and_never_returned(wbiz):
    with system_tx() as tx:
        enc = tx.val("select access_token_enc from whatsapp_accounts where phone_number_id = %s", [wbiz.pnid])
    assert "EAAG-test-token" not in enc
    assert "EAAG" not in wbiz.get("/api/integrations/status").text


def test_inbound_message_is_answered_through_cloud_api(client, wbiz, meta):
    meta.sent.clear()
    assert signed(client, inbound(wbiz.pnid, "919812300001", "Chennai la 50 lakhs budget ku 2BHK irukka?")).status_code == 200
    data = conv_for(wbiz, "+919812300001")
    assert data["customer"]["name"] == "Ravi" and data["conversation"]["channel"] == "whatsapp"
    out = [m for m in data["messages"] if m["direction"] == "out"]
    assert out and out[0]["status"] == "sent" and out[0]["wa_message_id"].startswith("wamid.OUT")
    assert meta.sent[0]["to"] == "919812300001" and meta.sent[0]["type"] == "text" and "P-1001" in meta.sent[0]["text"]["body"]
    assert meta.sent[0]["messaging_product"] == "whatsapp"


def test_duplicate_webhook_delivery_is_processed_once(client, wbiz, meta):
    payload = inbound(wbiz.pnid, "919812300002", "hello", msg_id="wamid.DUPLICATE1")
    signed(client, payload); signed(client, payload); signed(client, payload)
    data = conv_for(wbiz, "+919812300002")
    assert len([m for m in data["messages"] if m["direction"] == "in"]) == 1
    assert len([m for m in data["messages"] if m["direction"] == "out"]) == 1


def test_status_updates_are_tracked_and_never_regress(client, wbiz, meta):
    signed(client, inbound(wbiz.pnid, "919812300003", "hi"))
    wamid = [m for m in conv_for(wbiz, "+919812300003")["messages"] if m["direction"] == "out"][0]["wa_message_id"]
    status = lambda: [m for m in conv_for(wbiz, "+919812300003")["messages"] if m["wa_message_id"] == wamid][0]  # noqa: E731
    signed(client, status_event(wbiz.pnid, wamid, "read"))
    assert status()["status"] == "read"
    signed(client, status_event(wbiz.pnid, wamid, "delivered"))        # late, out-of-order event
    assert status()["status"] == "read"
    signed(client, status_event(wbiz.pnid, wamid, "failed", [{"code": 131026, "title": "Message undeliverable"}]))
    assert status()["status"] == "failed" and "131026" in status()["error"]


def test_transient_send_errors_are_retried_and_permanent_ones_recorded(client, wbiz, meta):
    meta.sent.clear(); meta.fail_next, meta.fail_status = 2, 500           # two 5xx then success (3 attempts allowed)
    signed(client, inbound(wbiz.pnid, "919812300004", "hi"))
    assert [m for m in conv_for(wbiz, "+919812300004")["messages"] if m["direction"] == "out"][0]["status"] == "sent"
    meta.fail_next, meta.fail_status = 1, 400                              # permanent error: no retry, recorded honestly
    signed(client, inbound(wbiz.pnid, "919812300005", "hi"))
    failed = [m for m in conv_for(wbiz, "+919812300005")["messages"] if m["direction"] == "out"][0]
    assert failed["status"] == "failed" and "simulated failure" in failed["error"] and meta.fail_next == 0


def test_media_messages_and_unknown_numbers(client, wbiz, meta):
    signed(client, inbound(wbiz.pnid, "919812300006", kind="image", extra={"image": {"id": "MEDIA1", "mime_type": "image/jpeg", "caption": "site photo"}}))
    msgs = conv_for(wbiz, "+919812300006")["messages"]
    assert msgs[0]["type"] == "image" and msgs[0]["media"]["id"] == "MEDIA1"
    assert "text messages" in msgs[1]["body"]
    assert signed(client, inbound("000000000001", "919812300007", "hello")).status_code == 200   # unknown number: acknowledged, ignored
    with system_tx() as tx:
        assert tx.val("select count(*) from customers where phone = '+919812300007'") == 0


def test_24_hour_window_and_templates(client, wbiz, meta):
    signed(client, inbound(wbiz.pnid, "919812300008", "hi"))
    conv_id = conv_for(wbiz, "+919812300008")["conversation"]["id"]
    assert wbiz.post(f"/api/conversations/{conv_id}/messages", {"body": "Hello from staff"}).json()["status"] == "sent"
    with tenant_tx(wbiz.tenant_id) as tx:
        tx.q("update conversations set last_customer_message_at = now() - interval '25 hours' where id = %s", [conv_id])
    r = wbiz.post(f"/api/conversations/{conv_id}/messages", {"body": "Are you still interested?"})
    assert r.status_code == 409 and "template" in r.json()["detail"]
    meta.sent.clear()
    r = wbiz.post(f"/api/conversations/{conv_id}/template", {"name": "visit_reminder", "language": "en", "params": ["Ravi", "Saturday 10 AM"]})
    assert r.status_code == 200 and r.json()["status"] == "sent"
    tpl = meta.sent[0]
    assert tpl["type"] == "template" and tpl["template"]["name"] == "visit_reminder"
    assert [p["text"] for p in tpl["template"]["components"][0]["parameters"]] == ["Ravi", "Saturday 10 AM"]
    assert wbiz.get("/api/whatsapp/templates").json()["templates"][0]["name"] == "visit_reminder"


def test_opt_out_is_respected(client, wbiz, meta):
    signed(client, inbound(wbiz.pnid, "919812300009", "hi"))
    signed(client, inbound(wbiz.pnid, "919812300009", "STOP"))
    data = conv_for(wbiz, "+919812300009")
    assert data["customer"]["opted_in"] is False and "unsubscribed" in data["messages"][-1]["body"]
    meta.sent.clear()
    signed(client, inbound(wbiz.pnid, "919812300009", "2 BHK in Adyar?"))
    assert meta.sent == []                                                          # no automated replies after opt-out
    assert wbiz.post(f"/api/conversations/{data['conversation']['id']}/messages", {"body": "promo"}).status_code == 409
    signed(client, inbound(wbiz.pnid, "919812300009", "START"))
    assert conv_for(wbiz, "+919812300009")["customer"]["opted_in"] is True


def test_number_cannot_be_claimed_by_another_business(client, wbiz, meta, other):
    r = other.post("/api/integrations/whatsapp", {"phone_number_id": wbiz.pnid, "waba_id": "999999", "access_token": "EAAG-test-token-" + "y" * 30})
    assert r.status_code == 409


def test_connection_status_is_reported_honestly(client, meta):
    acc = make_business(client, "Unconnected")
    st = acc.get("/api/integrations/status").json()
    assert st["whatsapp"]["accounts"] == [] and st["llm"]["simulated"] is True and st["database"]["status"] == "connected"
    wa.set_http(httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"error": {"message": "Invalid OAuth access token", "code": 190}}))))
    try:
        r = acc.post("/api/integrations/whatsapp", {"phone_number_id": "55555000001", "waba_id": "55555", "access_token": "EAAG-bad-token-" + "z" * 30})
        assert r.json()["status"] == "error" and "Invalid OAuth" in r.json()["last_error"]
    finally:
        wa.set_http(httpx.Client(transport=httpx.MockTransport(meta.handler)))
