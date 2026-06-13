"""FastAPI application factory and lifespan."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from typing import Callable

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from msi_bridge.config import settings
from msi_bridge.models import HealthResponse
from msi_bridge.mystic_light import register as register_mystic_light
from msi_bridge.mystic_light.sdk.controller import MysticLightController
from msi_bridge.runtime import configure_logging, web_dir

logger = logging.getLogger("msi_bridge")
configure_logging(settings.log_level)


def create_app(controller_factory: Callable[[], MysticLightController] | None = None) -> FastAPI:
    if controller_factory is None:
        def controller_factory():
            from pathlib import Path
            dat = Path(settings.msi_dat_path) if settings.msi_dat_path else None
            return MysticLightController(
                wait_timeout_s=settings.msi_wait_timeout_s, dat_path=dat,
                auto_free_allsync=settings.msi_auto_free_allsync,
            )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        ctrl = controller_factory()
        await ctrl.initialize()
        app.state.controller = ctrl
        from msi_bridge.mystic_light.api.ws import WsBroadcaster
        app.state.broadcaster = WsBroadcaster()
        bcast_task = asyncio.create_task(app.state.broadcaster.run_forever(ctrl))
        pacer_task = asyncio.create_task(ctrl.run_pacer())
        try:
            yield
        finally:
            bcast_task.cancel()
            pacer_task.cancel()
            for t in (bcast_task, pacer_task):
                with suppress(asyncio.CancelledError):
                    await t
            await ctrl.release()

    app = FastAPI(title="MSI Bridge", lifespan=lifespan)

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

    @app.get("/healthz", response_model=HealthResponse)
    async def healthz(request: Request):
        ctrl: MysticLightController = request.app.state.controller
        if ctrl.initialized:
            return HealthResponse(status="ok", sdk_initialized=True,
                                  areas=len(ctrl.areas), pending=ctrl.pending,
                                  last_apply=ctrl.last_apply)
        return HealthResponse(status="degraded", sdk_initialized=False, areas=0,
                              error=ctrl.init_error, pending=ctrl.pending,
                              last_apply=ctrl.last_apply)

    @app.post("/recover")
    async def recover(request: Request):
        """Re-bind to the hardware (release current handle and re-init).

        Useful after MSI Center was opened/closed and now holds/released the
        device handle. No admin required with the .NET backend.
        """
        ctrl: MysticLightController = request.app.state.controller
        ok = await ctrl.recover()
        return JSONResponse(
            status_code=200 if ok else 503,
            content={"recovered": ok, "attempts": ctrl._recovery_attempts},
        )

    register_mystic_light(app)

    _web_dir = web_dir()
    if settings.ui_enabled and _web_dir.is_dir():
        app.mount("/", StaticFiles(directory=_web_dir, html=True), name="static")

    return app


app = create_app()
