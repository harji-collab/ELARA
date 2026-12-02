from .conftest import register


def test_register_login_me(client):
    acc = register(client, "owner1@example.com", "s3cretpass")
    me = acc.get("/api/me").json()
    assert me["email"] == "owner1@example.com" and me["tenants"] == [] and me["is_platform_admin"] is False
    assert client.post("/api/auth/login", json={"email": "owner1@example.com", "password": "s3cretpass"}).status_code == 200
    assert client.post("/api/auth/login", json={"email": "owner1@example.com", "password": "wrong-pass"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "whatever1"}).status_code == 401


def test_duplicate_and_weak_registration(client):
    register(client, "dup@example.com")
    assert client.post("/api/auth/register", json={"email": "dup@example.com", "password": "password123", "full_name": "x"}).status_code == 409
    assert client.post("/api/auth/register", json={"email": "weak@example.com", "password": "short", "full_name": "x"}).status_code == 422
    assert client.post("/api/auth/register", json={"email": "not-an-email", "password": "password123", "full_name": "x"}).status_code == 422


def test_protected_routes_require_valid_token(client):
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/tenant", headers={"Authorization": "Bearer garbage", "X-Tenant-ID": "x"}).status_code == 401
    assert client.get("/api/admin/overview").status_code == 401


def test_password_is_hashed(client):
    from app.db import system_tx
    register(client, "hash@example.com", "plain-text-pass")
    with system_tx() as tx:
        h = tx.val("select password_hash from users where email = 'hash@example.com'")
    assert h.startswith("$2") and "plain-text-pass" not in h


def test_super_admin_bootstrap_and_gate(client, root):
    assert root.get("/api/me").json()["is_platform_admin"] is True
    assert root.get("/api/admin/overview").status_code == 200
    assert register(client).get("/api/admin/overview").status_code == 403


def test_registration_cannot_promote_matching_admin_email(client, monkeypatch):
    from app.db import system_tx

    email = "unverified-admin-claim@example.com"
    monkeypatch.setenv("SUPER_ADMIN_EMAILS", email)  # Legacy setting must have no effect.
    acc = register(client, email)
    assert acc.get("/api/me").json()["is_platform_admin"] is False
    with system_tx() as tx:
        assert tx.one("select 1 from platform_admins p join users u on u.id = p.user_id where u.email = %s", [email]) is None


def test_explicit_admin_provisioning_preserves_existing_account(client):
    from app.provision_admin import provision_platform_admin

    acc = register(client, "operator-provisioned@example.com")
    user_id = acc.get("/api/me").json()["id"]
    provision_platform_admin(user_id)
    assert acc.get("/api/me").json()["is_platform_admin"] is True
    # Repeating the controlled operation is safe and does not alter credentials or account identity.
    provision_platform_admin(user_id)
    assert acc.get("/api/me").json()["id"] == user_id
