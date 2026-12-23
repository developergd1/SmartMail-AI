"""Base workspace-scoped document contract for user-isolated collections."""

from datetime import datetime
from pydantic import BaseModel, Field

from app.utils.datetime import utc_now


class WorkspaceScopedModel(BaseModel):
    """Base schema for workspace-isolated entities introduced in Phase 2 and beyond."""

    workspace_id: str = Field(..., description="Owning independent workspace identifier.")
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
