from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app import deps, provision_admin
from app.security import hash_password, verify_password


def test_password_hash_uses_full_utf8_input_beyond_bcrypt_boundary():
    first = "a" * 72 + "first"
    second = "a" * 72 + "other"
    hashed = hash_password(first)
    assert hashed.startswith("$elara-sha256$")
    assert verify_password(first, hashed)
    assert not verify_password(second, hashed)


def test_legacy_bcrypt_password_hash_remains_verifiable():
    import bcrypt

    legacy = bcrypt.hashpw(b"legacy-password", bcrypt.gensalt()).decode()
    assert verify_password("legacy-password", legacy)


def test_authenticated_email_match_never_grants_admin(monkeypatch):
    email = "unverified-admin@example.invalid"
    user_id = str(uuid4())

    class Tx:
        def __init__(self):
            self.promotions = []

        def one(self, sql, params=None):
            if "from users" in sql:
                return {"id": user_id, "email": email, "full_name": "Unverified"}
            if "from platform_admins" in sql:
                return None
            raise AssertionError("Unexpected database query")

        def q(self, sql, params=None):
            self.promotions.append((sql, params))
            return []

    tx = Tx()

    @contextmanager
    def fake_system_tx():
        yield tx

    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_mode="local", admin_emails={email}))
    monkeypatch.setattr(deps, "decode_token", lambda _: {"sub": user_id, "email": email})
    monkeypatch.setattr(deps, "system_tx", fake_system_tx)

    user = deps.current_user("Bearer test-token")

    assert user.email == email
    assert user.is_platform_admin is False
    assert tx.promotions == []


def test_supabase_email_link_is_rejected_without_external_verification(monkeypatch):
    user_id = str(uuid4())
    queries = []

    class Tx:
        def one(self, sql, params=None):
            queries.append(sql)
            if "from users where id" in sql:
                return None
            raise AssertionError("Email linking must not be attempted before verification")

        def q(self, sql, params=None):
            raise AssertionError("Unverified identity must not receive an admin grant")

    @contextmanager
    def fake_system_tx():
        yield Tx()

    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(auth_mode="supabase"))
    monkeypatch.setattr(deps, "decode_token", lambda _: {"sub": user_id, "email": "unverified@example.invalid"})
    monkeypatch.setattr(deps, "system_tx", fake_system_tx)

    def reject_unverified(*_):
        raise HTTPException(401, "A verified account is required")

    monkeypatch.setattr(deps, "_verified_supabase_identity", reject_unverified)
    with pytest.raises(HTTPException) as err:
        deps.current_user("Bearer test-token")
    assert err.value.status_code == 401
    assert len(queries) == 1


def test_supabase_verification_requires_confirmed_email_and_matching_subject(monkeypatch):
    subject = str(uuid4())
    email = "verified@example.invalid"
    monkeypatch.setattr(deps, "get_settings", lambda: SimpleNamespace(
        supabase_url="https://example.supabase.co", supabase_anon_key="test-public-key"))

    class Response:
        status_code = 200

        def json(self):
            return {"id": subject, "email": email, "email_confirmed_at": None}

    monkeypatch.setattr(deps.httpx, "get", lambda *args, **kwargs: Response())
    with pytest.raises(HTTPException) as err:
        deps._verified_supabase_identity("test-token", {"sub": subject, "email": email})
    assert err.value.status_code == 401


def test_admin_provisioning_uses_existing_user_uuid_only(monkeypatch):
    user_id = str(uuid4())
    calls = []

    class Tx:
        def one(self, sql, params=None):
            calls.append((sql, params))
            return {"id": user_id}

        def q(self, sql, params=None):
            calls.append((sql, params))
            return []

    @contextmanager
    def fake_system_tx():
        yield Tx()

    monkeypatch.setattr(provision_admin, "system_tx", fake_system_tx)
    provision_admin.provision_platform_admin(user_id)

    assert len(calls) == 2
    assert str(calls[0][1][0]) == user_id
    assert "insert into platform_admins" in calls[1][0]
    assert calls[1][1] == [user_id]


def test_admin_provisioning_fails_for_invalid_or_unknown_user(monkeypatch):
    with pytest.raises(ValueError, match="valid existing user UUID"):
        provision_admin.provision_platform_admin("not-a-uuid")

    class Tx:
        def one(self, sql, params=None):
            return None

    @contextmanager
    def fake_system_tx():
        yield Tx()

    monkeypatch.setattr(provision_admin, "system_tx", fake_system_tx)
    with pytest.raises(ValueError, match="No existing user"):
        provision_admin.provision_platform_admin(str(uuid4()))
