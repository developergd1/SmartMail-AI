"""Shared pytest fixtures for SmartMail AI Phase 2 tests."""

from unittest.mock import patch
import mongomock
import pytest
from fastapi.testclient import TestClient

from app.core.database import db_manager
from app.main import create_application
from app.middleware.rate_limiter import rate_limiter
from app.services.email_delivery import get_dev_delivery_outbox


@pytest.fixture()
def mock_db():
    """Provide an isolated in-memory MongoDB database with Phase 2 indexes."""
    client = mongomock.MongoClient(tz_aware=True)
    db = client["smartmail_ai_test"]
    db_manager.set_database_for_testing(db)
    rate_limiter.reset()
    get_dev_delivery_outbox().last_dispatched.clear()
    yield db
    db_manager._database = None
    db_manager._client = None


@pytest.fixture()
def client(mock_db):
    """FastAPI TestClient backed by isolated mongomock database."""
    with (
        patch("app.main.connect_to_mongo", return_value=True),
        patch("app.main.close_mongo_connection"),
    ):
        app = create_application()
        with TestClient(app) as test_client:
            yield test_client
