import psycopg
import pytest

from app.db import system_tx, tenant_tx

from .conftest import make_business, register


def test_cannot_use_another_tenants_id(biz, other):
    stolen = {"Authorization": biz.h["Authorization"], "X-Tenant-ID": other.tenant_id}
    for url in ("/api/tenant", "/api/conversations", "/api/leads", "/api/properties", "/api/kb/documents", "/api/analytics/overview"):
        assert biz.c.get(url, headers=stolen).status_code == 403, url
    assert biz.c.post("/api/simulator/message", headers=stolen, json={"text": "hi"}).status_code == 403


def test_missing_or_malformed_tenant_header(biz):
    auth = {"Authorization": biz.h["Authorization"]}
    assert biz.c.get("/api/tenant", headers=auth).status_code == 400
    assert biz.c.get("/api/tenant", headers={**auth, "X-Tenant-ID": "1; drop table tenants"}).status_code == 400


def test_cross_tenant_object_ids_are_invisible(biz, other):
    conv_id = other.say("2 BHK in Velachery under 50 lakhs", phone="+919811100001")["conversation"]["id"]
    prop_id = other.get("/api/properties").json()[0]["id"]
    lead_id = other.get("/api/leads").json()[0]["id"]
    assert biz.get(f"/api/conversations/{conv_id}").status_code == 404
    assert biz.post(f"/api/conversations/{conv_id}/messages", {"body": "hello"}).status_code == 404
    assert biz.post(f"/api/conversations/{conv_id}/action", {"action": "takeover"}).status_code == 404
    assert biz.patch(f"/api/leads/{lead_id}", {"status": "won"}).status_code == 404
    assert biz.delete(f"/api/properties/{prop_id}").status_code == 404
    assert conv_id not in [c["id"] for c in biz.get("/api/conversations").json()]
    assert other.get(f"/api/conversations/{conv_id}").status_code == 200  # owner still sees it


def test_rls_blocks_cross_tenant_sql_even_without_where_clause(biz, other):
    """The database itself enforces isolation: these queries carry no tenant filter at all."""
    with system_tx() as tx:
        total = tx.val("select count(*) from properties")
    with tenant_tx(biz.tenant_id) as tx:
        mine = tx.q("select tenant_id from properties")
        assert mine and all(str(r["tenant_id"]) == biz.tenant_id for r in mine) and len(mine) < total
        assert tx.val("select count(*) from tenants") == 1
        assert tx.q("update properties set name = 'hacked' where tenant_id = %s returning id", [other.tenant_id]) == []
        assert tx.q("delete from kb_chunks where tenant_id = %s returning id", [other.tenant_id]) == []


def test_rls_blocks_writing_into_another_tenant(biz, other):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(biz.tenant_id) as tx:
            tx.q("insert into leads (tenant_id, phone) values (%s, '+911234567890')", [other.tenant_id])
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        with tenant_tx(biz.tenant_id) as tx:
            tx.q("insert into leads (tenant_id, phone) values (%s, '+911234567891')", [biz.tenant_id])  # own row: allowed
            tx.q("update leads set tenant_id = %s", [other.tenant_id])                                  # moving it out: blocked


def test_tenant_role_cannot_change_plan_or_status_or_audit(biz):
    for sql in ("update tenants set plan_id = 'business'", "update tenants set status = 'active', usage_limit_override = 999999",
                "delete from audit_logs", "select * from platform_admins", "select * from schema_migrations", "update audit_logs set action = 'x'", "select password_hash from users"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with tenant_tx(biz.tenant_id) as tx:
                tx.q(sql)


def test_every_tenant_table_has_rls_enabled():
    with system_tx() as tx:
        rows = tx.q("select c.relname, c.relrowsecurity from pg_class c join pg_namespace n on n.oid = c.relnamespace "
                    "join information_schema.columns col on col.table_name = c.relname and col.table_schema = 'public' "
                    "where n.nspname = 'public' and c.relkind = 'r' and col.column_name = 'tenant_id'")
    assert rows and all(r["relrowsecurity"] for r in rows), [r["relname"] for r in rows if not r["relrowsecurity"]]


def test_role_based_access(client, biz):
    r = biz.post("/api/team", {"email": "staff-rbac@example.com", "full_name": "Staff", "role": "support_staff", "password": "staffpass123"})
    assert r.status_code == 200, r.text
    tok = client.post("/api/auth/login", json={"email": "staff-rbac@example.com", "password": "staffpass123"}).json()["access_token"]
    h = {"Authorization": f"Bearer {tok}", "X-Tenant-ID": biz.tenant_id}
    assert client.get("/api/conversations", headers=h).status_code == 200            # may handle conversations
    assert client.put("/api/agent-config", headers=h, json={"agent_name": "Evil"}).status_code == 403
    assert client.post("/api/properties", headers=h, json={"name": "X", "location": "Y", "price": 1, "bhk": 1}).status_code == 403
    assert client.post("/api/team", headers=h, json={"email": "a@b.co", "role": "admin", "password": "password123"}).status_code == 403
    assert client.post("/api/integrations/whatsapp", headers=h, json={"phone_number_id": "123456", "waba_id": "123456", "access_token": "x" * 30}).status_code == 403
    assert client.get("/api/audit-logs", headers=h).status_code == 403
    assert client.post("/api/billing/subscribe", headers=h, json={"plan_id": "business"}).status_code == 403
    assert biz.patch(f"/api/team/{r.json()['id']}", {"role": "agent_manager"}).status_code == 200
    assert client.put("/api/agent-config", headers=h, json={"agent_name": "Meena"}).status_code == 200  # agent_manager may configure the AI
    owner_id = biz.get("/api/me").json()["id"]
    assert biz.delete(f"/api/team/{owner_id}").status_code == 403  # owner cannot be removed


def test_super_admin_needs_owner_approved_grant_to_read_conversations(client, biz, root):
    conv_id = biz.say("hello", phone="+919811100002")["conversation"]["id"]
    assert biz.tenant_id in [t["id"] for t in root.get("/api/admin/tenants").json()]       # metadata is visible
    assert "messages" not in str(root.get("/api/admin/tenants").json()[0].keys())
    assert root.get(f"/api/admin/tenants/{biz.tenant_id}/conversations").status_code == 403  # contents are not
    # an admin is not a tenant member: the tenant API refuses them too
    assert client.get("/api/conversations", headers={**root.h, "X-Tenant-ID": biz.tenant_id}).status_code == 403
    g = root.post(f"/api/admin/tenants/{biz.tenant_id}/support-access", {"reason": "Investigating failed deliveries reported by owner"})
    assert g.status_code == 200
    assert root.get(f"/api/admin/tenants/{biz.tenant_id}/conversations").status_code == 403  # requested != approved
    assert biz.post(f"/api/support-access/{g.json()['id']}/decide", {"approve": True, "hours": 2}).status_code == 200
    assert root.get(f"/api/admin/tenants/{biz.tenant_id}/conversations").status_code == 200
    assert root.get(f"/api/admin/tenants/{biz.tenant_id}/conversations/{conv_id}").json()["messages"]
    actions = [a["action"] for a in biz.get("/api/audit-logs").json()]
    assert "support_access.requested" in actions and "support_access.approved" in actions and "support_access.used" in actions
    assert biz.post(f"/api/support-access/{g.json()['id']}/decide", {"approve": False}).json()["status"] == "revoked"
    assert root.get(f"/api/admin/tenants/{biz.tenant_id}/conversations").status_code == 403


def test_user_with_two_businesses_sees_each_separately(client):
    a = make_business(client, "First")
    r = a.post("/api/tenants", {"name": "Second Branch", "industry": "real_estate"})
    second = r.json()["id"]
    assert len(a.get("/api/me").json()["tenants"]) == 2
    assert len(a.get("/api/properties").json()) > 0
    assert client.get("/api/properties", headers={"Authorization": a.h["Authorization"], "X-Tenant-ID": second}).json() == []
