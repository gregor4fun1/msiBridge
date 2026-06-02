"""FastAPI application factory and lifespan."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from msi_bridge.config import settings
from msi_bridge.errors import MLAPIStatusError, mlapi_status_to_http
from msi_bridge.models import ErrorResponse, HealthResponse
from msi_bridge.sdk.controller import MysticLightController

logger = logging.getLogger("msi_bridge")
logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s",
)


def create_app(controller_factory: Callable[[], MysticLightController] | None = None) -> FastAPI:
    if controller_factory is None:
        def controller_factory():
            return MysticLightController(dll_path=settings.dll_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ctrl = controller_factory()
        await ctrl.initialize()
        app.state.controller = ctrl
        from msi_bridge.api.ws import WsBroadcaster
        app.state.broadcaster = WsBroadcaster()
        task = asyncio.create_task(app.state.broadcaster.run_forever(ctrl))
        try:
            yield
        finally:
            task.cancel()
            await ctrl.release()

    app = FastAPI(title="MSI Mystic Light Bridge", lifespan=lifespan)

    # CORS — explicit list overrides regex default
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )
    else:
        app.add_middleware(
            CORSMiddleware,
            allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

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

    @app.get("/healthz", response_model=HealthResponse)
    async def healthz(request: Request):
        ctrl: MysticLightController = request.app.state.controller
        if ctrl.initialized:
            return HealthResponse(status="ok", sdk_initialized=True, areas=len(ctrl.areas))
        return HealthResponse(
            status="degraded",
            sdk_initialized=False,
            areas=0,
            error=ctrl.init_error,
        )

    from msi_bridge.api.devices import router as devices_router
    from msi_bridge.api.led import router as led_router
    from msi_bridge.api.ws import router as ws_router

    app.include_router(devices_router)
    app.include_router(led_router, prefix="/led")
    app.include_router(ws_router)

    return app


app = create_app()
