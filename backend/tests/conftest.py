import os
import uuid
from urllib.parse import urlparse

os.environ.update({
    "ENV": "test",
    "DATABASE_URL": os.environ.get("TEST_DATABASE_URL", "postgresql://postgres@127.0.0.1:5433/tnai_test"),
    "AUTH_MODE": "local", "LLM_PROVIDER": "simulated", "GEMINI_API_KEY": "", "GROQ_API_KEY": "",
    "WHATSAPP_VERIFY_TOKEN": "verify-me", "WHATSAPP_APP_SECRET": "app-secret", "RAZORPAY_WEBHOOK_SECRET": "rzp-secret",
    "RAZORPAY_KEY_ID": "", "RAZORPAY_KEY_SECRET": "", "CRON_SECRET": "cron",
})

import psycopg  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import migrate  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.db import system_tx  # noqa: E402
from app.main import app  # noqa: E402
from app.provision_admin import provision_platform_admin  # noqa: E402
from app.seed import seed_faqs, seed_properties  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database():
    url = get_settings().database_url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    database_name = parsed.path.lstrip("/")
    assert os.environ.get("TEST_DATABASE_URL"), "set TEST_DATABASE_URL explicitly to a dedicated local test database"
    assert host in {"127.0.0.1", "localhost", "::1"} and database_name == "tnai_test", \
        "tests may reset only the local tnai_test database"
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute("drop schema if exists public cascade; create schema public; drop schema if exists app cascade")
    migrate.run(url, quiet=True)
    yield


@pytest.fixture(scope="session")
def client(database):
    with TestClient(app) as c:
        yield c


class Account:
    def __init__(self, client, token, tenant_id=None, email=None):
        self.c, self.token, self.tenant_id, self.email = client, token, tenant_id, email

    @property
    def h(self):
        h = {"Authorization": f"Bearer {self.token}"}
        if self.tenant_id:
            h["X-Tenant-ID"] = self.tenant_id
        return h

    def get(self, url, **kw): return self.c.get(url, headers=self.h, **kw)
    def post(self, url, json=None, **kw): return self.c.post(url, headers=self.h, json=json, **kw)
    def put(self, url, json=None): return self.c.put(url, headers=self.h, json=json)
    def patch(self, url, json=None): return self.c.patch(url, headers=self.h, json=json)
    def delete(self, url): return self.c.delete(url, headers=self.h)

    def say(self, text, phone="+919876500001"):
        r = self.post("/api/simulator/message", {"phone": phone, "text": text})
        assert r.status_code == 200, r.text
        return r.json()

    def reply(self, text, phone="+919876500001") -> str:
        """All AI/system text sent in response to one customer message."""
        data = self.say(text, phone)
        n = len(data["result"].get("sent", []))
        return "\n".join(m["body"] for m in data["messages"][-n:]) if n else ""


def register(client, email=None, password="password123", name="Test User") -> Account:
    email = email or f"u{uuid.uuid4().hex[:10]}@example.com"
    r = client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name})
    assert r.status_code == 200, r.text
    return Account(client, r.json()["access_token"], email=email)


def make_business(client, name="Test Realty", seed=True, activate=True) -> Account:
    acc = register(client)
    r = acc.post("/api/tenants", {"name": f"{name} {uuid.uuid4().hex[:5]}", "industry": "real_estate"})
    assert r.status_code == 200, r.text
    acc.tenant_id = r.json()["id"]
    if seed:
        seed_properties(acc.tenant_id)
        seed_faqs(acc.tenant_id)
    if activate:
        assert acc.post("/api/tenant/activate").status_code == 200
    return acc


@pytest.fixture(scope="module")
def biz(client):
    return make_business(client)


@pytest.fixture(scope="module")
def other(client):
    return make_business(client, "Other Estates")


@pytest.fixture(scope="session")
def root(client):
    acc = register(client, "root@example.org", "rootpassword1")
    user_id = acc.get("/api/me").json()["id"]
    provision_platform_admin(user_id)
    return acc


def set_tenant(tenant_id, **cols):
    with system_tx() as tx:
        tx.update("tenants", tenant_id, cols)
