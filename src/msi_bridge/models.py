"""Bridge-level pydantic schemas shared across subsystems."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    sdk_initialized: bool
    areas: int
    error: str | None = None
    pending: int = 0
    last_apply: dict | None = None


class ErrorResponse(BaseModel):
    code: str
    mlapi_code: int
    message: str
    function: str
