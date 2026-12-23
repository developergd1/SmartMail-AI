"""Central API v1 router registration."""

from fastapi import APIRouter

from app.api.routes.admin import router as admin_router
from app.api.routes.auth import router as auth_router
from app.api.routes.dashboard import router as dashboard_router
from app.api.routes.documents import router as documents_router
from app.api.routes.email_accounts import router as email_accounts_router
from app.api.routes.health import router as health_router
from app.api.routes.users import router as users_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(dashboard_router)
api_router.include_router(email_accounts_router)
api_router.include_router(documents_router)
api_router.include_router(users_router)
api_router.include_router(admin_router)
