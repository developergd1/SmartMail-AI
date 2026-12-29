"""Repository responsible for checking MongoDB connectivity."""

from app.core.database import db_manager


class HealthRepository:
    """Encapsulates database ping checks separate from route handlers."""

    def is_database_reachable(self) -> bool:
        """Return True if the configured MongoDB client responds to ping."""
        return db_manager.ping()
