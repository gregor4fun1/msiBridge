from dataclasses import asdict

from fastapi import APIRouter, Request

from msi_bridge.models import DevicesResponse, LedAreaInfo, LedAreaState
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


@router.get("/led/state", response_model=LedAreaState)
async def get_state(type: str, index: int, request: Request) -> LedAreaState:
    ctrl: MysticLightController = request.app.state.controller
    return await ctrl.get_state(type, index)
