import pytest
from httpx import ASGITransport, AsyncClient
from listing_validator_api.config import get_settings


@pytest.fixture
async def core_mode_with_supabase(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon-test-key")
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-jwt-secret-at-least-32-chars!!")
    monkeypatch.setenv("CORE_MODE", "true")
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("AUTH_REQUIRED", "true")
    get_settings.cache_clear()

    from listing_validator_api.db import init_db
    from listing_validator_api.main import create_app

    app = create_app()
    await init_db()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http

    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)
    monkeypatch.setenv("CORE_MODE", "true")
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.delenv("AUTH_REQUIRED", raising=False)
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_core_mode_allows_anonymous_checks_even_with_supabase(core_mode_with_supabase):
    health = await core_mode_with_supabase.get("/health")
    assert health.status_code == 200
    assert health.json()["auth"] == "disabled"

    created = await core_mode_with_supabase.post(
        "/listings",
        json={"title": "2014 Civic", "description": "Anonymous core-mode check."},
    )
    assert created.status_code == 201, created.text
    assert created.json()["userId"] is None

    listed = await core_mode_with_supabase.get("/listings")
    assert listed.status_code == 200
    assert any(row["id"] == created.json()["id"] for row in listed.json())

    me = await core_mode_with_supabase.get("/me")
    assert me.status_code == 200
    assert me.json()["authRequired"] is False
