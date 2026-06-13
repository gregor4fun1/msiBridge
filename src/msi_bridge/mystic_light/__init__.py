"""MSI Mystic Light subsystem — RGB control, mounted under /mystic-light."""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from msi_bridge.models import ErrorResponse
from msi_bridge.mystic_light.errors import MLAPIStatusError, mlapi_status_to_http

logger = logging.getLogger("msi_bridge")


def register(app: FastAPI) -> None:
    """Mount the Mystic Light routes and exception handler onto the app."""
    from msi_bridge.mystic_light.api.router import router

    app.include_router(router, prefix="/mystic-light", tags=["Mystic Light"])

    @app.exception_handler(MLAPIStatusError)
    async def _mlapi_handler(request: Request, exc: MLAPIStatusError):
        logger.error("SDK %s failed: %s (%d)", exc.function, exc.message, exc.code)
        return JSONResponse(
            status_code=mlapi_status_to_http(exc.code),
            content=ErrorResponse(
                code=exc.name,
                mlapi_code=exc.code,
                message=exc.message,
                function=exc.function,
            ).model_dump(),
        )
