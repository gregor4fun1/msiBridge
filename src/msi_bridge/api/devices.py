from dataclasses import asdict

from fastapi import APIRouter, Request

from msi_bridge.models import DevicesResponse, LedAreaInfo
from msi_bridge.sdk.controller import MysticLightController

router = APIRouter()


@router.get("/devices", response_model=DevicesResponse)
async def get_devices(request: Request) -> DevicesResponse:
    ctrl: MysticLightController = request.app.state.controller
    return DevicesResponse(
        initialized=ctrl.initialized,
        init_error=ctrl.init_error,
        areas=[LedAreaInfo(**asdict(a)) for a in ctrl.areas],
    )
