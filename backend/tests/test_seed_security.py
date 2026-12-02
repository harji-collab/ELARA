import pytest

from app import seed


def test_demo_seed_requires_explicit_safe_environment(monkeypatch):
    monkeypatch.delenv("ENV", raising=False)
    monkeypatch.setenv("DEMO_OWNER_EMAIL", "demo-test@example.invalid")
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "a test-only password value")
    with pytest.raises(RuntimeError, match="explicitly set"):
        seed._demo_credentials()


def test_demo_seed_refuses_production(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("DEMO_OWNER_EMAIL", "demo-test@example.invalid")
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "a test-only password value")
    with pytest.raises(RuntimeError, match="development or test"):
        seed._demo_credentials()


def test_direct_demo_user_creation_refuses_unsafe_environment(monkeypatch):
    monkeypatch.setenv("ENV", "production")
    with pytest.raises(RuntimeError, match="development or test"):
        seed.create_user("demo-test@example.invalid", "test-only-credential", "Demo")


def test_demo_seed_requires_operator_supplied_credentials(monkeypatch):
    monkeypatch.setenv("ENV", "development")
    monkeypatch.delenv("DEMO_OWNER_EMAIL", raising=False)
    monkeypatch.delenv("DEMO_OWNER_PASSWORD", raising=False)
    with pytest.raises(RuntimeError, match="DEMO_OWNER_EMAIL and DEMO_OWNER_PASSWORD"):
        seed._demo_credentials()


def test_demo_seed_never_prints_credentials(monkeypatch, capsys):
    monkeypatch.setenv("ENV", "test")
    monkeypatch.setenv("DEMO_OWNER_EMAIL", "private-demo@example.invalid")
    monkeypatch.setenv("DEMO_OWNER_PASSWORD", "test-only-credential")
    monkeypatch.setattr(seed, "seed_demo", lambda: "test-tenant-id")

    seed.main()

    output = capsys.readouterr().out
    assert "private-demo@example.invalid" not in output
    assert "test-only-credential" not in output
    assert "test-tenant-id" in output
