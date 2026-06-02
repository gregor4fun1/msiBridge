from fastapi import APIRouter, HTTPException, Request, Response

from msi_bridge.models import (
    SetBrightnessRequest,
    SetColorRequest,
    SetSpeedRequest,
    SetStyleRequest,
)
from msi_bridge.sdk.controller import MysticLightController

router = APIRouter()


def _ctrl(request: Request) -> MysticLightController:
    return request.app.state.controller


@router.post("/color", status_code=204)
async def post_color(req: SetColorRequest, request: Request):
    await _ctrl(request).set_color(req.type, req.index, req.r, req.g, req.b)
    return Response(status_code=204)


@router.post("/style", status_code=204)
async def post_style(req: SetStyleRequest, request: Request):
    await _ctrl(request).set_style(req.type, req.index, req.style)
    return Response(status_code=204)
