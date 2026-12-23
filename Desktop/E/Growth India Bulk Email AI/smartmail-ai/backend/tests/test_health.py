"""Tests for health and database connectivity endpoints."""

from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import create_application


def test_application_health_returns_ok():
    with (
        patch("app.main.connect_to_mongo", return_value=True),
        patch("app.main.close_mongo_connection"),
    ):
        app = create_application()
        with TestClient(app) as client:
            response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "message": "SmartMail AI backend is running",
    }


def test_database_health_returns_200_when_connected():
    with (
        patch("app.main.connect_to_mongo", return_value=True),
        patch("app.main.close_mongo_connection"),
        patch("app.repositories.health_repository.db_manager.ping", return_value=True),
    ):
        app = create_application()
        with TestClient(app) as client:
            response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["connected"] is True
    assert payload["database"] == "smartmail_ai"


def test_database_health_returns_503_without_leaking_credentials():
    with (
        patch("app.main.connect_to_mongo", return_value=False),
        patch("app.main.close_mongo_connection"),
        patch("app.repositories.health_repository.db_manager.ping", return_value=False),
    ):
        app = create_application()
        with TestClient(app) as client:
            response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "error"
    assert payload["connected"] is False
    assert "mongodb://" not in response.text
    assert "27017" not in response.text


def test_cors_headers_allow_configured_frontend_origin():
    with (
        patch("app.main.connect_to_mongo", return_value=True),
        patch("app.main.close_mongo_connection"),
    ):
        app = create_application()
        with TestClient(app) as client:
            response = client.options(
                "/api/v1/health",
                headers={
                    "Origin": "http://localhost:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )

    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"
