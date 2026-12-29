"""Service layer for application and database health verification."""

from app.core.config import get_settings
from app.repositories.health_repository import HealthRepository
from app.schemas.health import DatabaseHealthResponse, HealthResponse


class HealthService:
    """Coordinates health status checks across application and database layers."""

    def __init__(self, repository: HealthRepository | None = None) -> None:
        self._repository = repository or HealthRepository()

    def get_application_health(self) -> HealthResponse:
        """Return basic application availability status."""
        return HealthResponse(
            status="ok",
            message="SmartMail AI backend is running",
        )

    def get_database_health(self) -> DatabaseHealthResponse:
        """Check MongoDB reachability without exposing sensitive connection details."""
        settings = get_settings()
        is_connected = self._repository.is_database_reachable()

        if is_connected:
            return DatabaseHealthResponse(
                status="ok",
                database=settings.database_name,
                connected=True,
                message="MongoDB connection is healthy",
            )

        return DatabaseHealthResponse(
            status="error",
            database=settings.database_name,
            connected=False,
            message="MongoDB is currently unreachable",
        )
