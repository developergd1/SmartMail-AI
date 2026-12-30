"""Tests for Render production environment resolution and SPA routing."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import create_application


def test_render_external_url_resolves_production_urls(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "prod-test-secret-key-at-least-32-chars")
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://smartmail-ai.onrender.com")
    monkeypatch.delenv("APP_DEBUG", raising=False)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    monkeypatch.delenv("FRONTEND_URL", raising=False)
    monkeypatch.delenv("FRONTEND_BASE_URL", raising=False)
    monkeypatch.delenv("BACKEND_BASE_URL", raising=False)
    monkeypatch.delenv("GOOGLE_REDIRECT_URI", raising=False)
    monkeypatch.delenv("MICROSOFT_REDIRECT_URI", raising=False)

    settings = get_settings()
    assert settings.app_debug is False
    assert settings.cookie_secure is True
    assert settings.backend_base_url == "https://smartmail-ai.onrender.com"
    assert settings.frontend_base_url == "https://smartmail-ai.onrender.com"
    assert (
        settings.google_redirect_uri
        == "https://smartmail-ai.onrender.com/api/v1/email-accounts/gmail/callback"
    )
    assert (
        settings.microsoft_redirect_uri
        == "https://smartmail-ai.onrender.com/api/v1/email-accounts/outlook/callback"
    )
    assert "https://smartmail-ai.onrender.com" in settings.cors_origins
    get_settings.cache_clear()


def test_spa_routes_and_api_404_separation():
    with (
        patch("app.main.connect_to_mongo", return_value=True),
        patch("app.main.close_mongo_connection"),
    ):
        app = create_application()
        with TestClient(app) as client:
            root_res = client.get("/")
            assert root_res.status_code == 200

            login_res = client.get("/login")
            assert login_res.status_code == 200

            api_missing = client.get("/api/v1/does-not-exist")
            assert api_missing.status_code == 404


def test_render_runtime_env_flags_are_parsed(monkeypatch):
    get_settings.cache_clear()
    monkeypatch.setenv("CAMPAIGN_WORKER_ENABLED", "false")
    monkeypatch.setenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "10000")

    settings = get_settings()
    assert settings.campaign_worker_enabled is False
    assert settings.mongodb_server_selection_timeout_ms == 10000
    get_settings.cache_clear()
