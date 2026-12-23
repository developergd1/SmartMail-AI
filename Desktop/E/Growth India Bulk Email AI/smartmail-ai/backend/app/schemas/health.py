"""Health check response schemas."""

from typing import Literal
from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Response model for the application health endpoint."""

    status: Literal["ok", "error"]
    message: str


class DatabaseHealthResponse(BaseModel):
    """Response model for the MongoDB connectivity endpoint."""

    status: Literal["ok", "error"]
    database: str
    connected: bool
    message: str
