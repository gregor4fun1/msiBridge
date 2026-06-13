from fastapi import APIRouter, Request

from msi_bridge.mystic_light.models import DevicesResponse, LedAreaState
from msi_bridge.mystic_light.sdk.controller import MysticLightController

router = APIRouter()


@router.get("/devices", response_model=DevicesResponse)
async def get_devices(request: Request) -> DevicesResponse:
    ctrl: MysticLightController = request.app.state.controller
    return DevicesResponse(
        initialized=ctrl.initialized,
        init_error=ctrl.init_error,
        areas=await ctrl.read_live_state(),
    )


@router.get("/led/state", response_model=LedAreaState)
async def get_state(type: str, index: int, request: Request) -> LedAreaState:
    ctrl: MysticLightController = request.app.state.controller
    return await ctrl.get_state(type, index)
