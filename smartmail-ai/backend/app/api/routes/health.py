"""Health-check API endpoints."""

from fastapi import APIRouter, Response, status

from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.services.health_service import HealthService

router = APIRouter(prefix="/health", tags=["Health"])
_health_service = HealthService()


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Application health check",
)
def check_health() -> HealthResponse:
    """Verify the FastAPI application is running."""
    return _health_service.get_application_health()


@router.get(
    "/database",
    response_model=DatabaseHealthResponse,
    summary="MongoDB connectivity check",
)
def check_database_health(response: Response) -> DatabaseHealthResponse:
    """Verify whether MongoDB is reachable without exposing connection details."""
    result = _health_service.get_database_health()
    if not result.connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result


@router.get(
    "/ready",
    response_model=DatabaseHealthResponse,
    summary="Readiness check verifying essential database dependency",
)
def check_readiness(response: Response) -> DatabaseHealthResponse:
    """Verify application readiness without exposing secrets."""
    result = _health_service.get_database_health()
    if not result.connected:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
