import logging

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse

from msi_bridge.mystic_light.models import (
    ApplyRequest,
    SetBrightnessRequest,
    SetColorRequest,
    SetSpeedRequest,
    SetStyleRequest,
)
from msi_bridge.mystic_light.sdk.controller import MysticLightController

logger = logging.getLogger("msi_bridge.api")

router = APIRouter()


def _ctrl(request: Request) -> MysticLightController:
    return request.app.state.controller


@router.post("/apply")
async def post_apply(req: ApplyRequest, request: Request):
    logger.info("POST /mystic-light/apply -> %d areas", len(req.areas))
    items = [a.model_dump() for a in req.areas]
    failures = await _ctrl(request).apply_bulk(items)
    if failures:
        return JSONResponse(status_code=422, content={"failures": failures})
    return Response(status_code=202)


@router.post("/color", status_code=202)
async def post_color(req: SetColorRequest, request: Request):
    logger.info("POST /mystic-light/color -> %s[%d] rgb=(%d,%d,%d)",
                req.type, req.index, req.r, req.g, req.b)
    await _ctrl(request).set_color(req.type, req.index, req.r, req.g, req.b)
    return Response(status_code=202)


@router.post("/style", status_code=202)
async def post_style(req: SetStyleRequest, request: Request):
    logger.info("POST /mystic-light/style -> %s[%d] style=%r",
                req.type, req.index, req.style)
    await _ctrl(request).set_style(req.type, req.index, req.style, req.params)
    return Response(status_code=202)


@router.post("/brightness", status_code=202)
async def post_brightness(req: SetBrightnessRequest, request: Request):
    logger.info("POST /mystic-light/brightness -> %s[%d] level=%d",
                req.type, req.index, req.level)
    ctrl = _ctrl(request)
    area = ctrl.get_area(req.type, req.index)
    if area is None:
        raise HTTPException(status_code=404, detail={
            "code": "MLAPI_DEVICE_NOT_FOUND",
            "mlapi_code": -102,
            "message": f"Unknown area ({req.type}, {req.index})",
            "function": "POST /mystic-light/brightness",
        })
    if area.max_bright == 0:
        raise HTTPException(status_code=409, detail={
            "code": "MLAPI_NOT_SUPPORTED",
            "mlapi_code": -103,
            "message": "brightness not supported for this area",
            "function": "POST /mystic-light/brightness",
        })
    if req.level > area.max_bright:
        raise HTTPException(status_code=422, detail=[{
            "type": "value_error",
            "loc": ["body", "level"],
            "msg": f"level {req.level} exceeds max_bright={area.max_bright}",
        }])
    await ctrl.set_brightness(req.type, req.index, req.level)
    return Response(status_code=202)


@router.post("/speed", status_code=202)
async def post_speed(req: SetSpeedRequest, request: Request):
    logger.info("POST /mystic-light/speed -> %s[%d] speed=%d",
                req.type, req.index, req.speed)
    ctrl = _ctrl(request)
    area = ctrl.get_area(req.type, req.index)
    if area is None:
        raise HTTPException(status_code=404, detail={
            "code": "MLAPI_DEVICE_NOT_FOUND",
            "mlapi_code": -102,
            "message": f"Unknown area ({req.type}, {req.index})",
            "function": "POST /mystic-light/speed",
        })
    if area.max_speed == 0:
        raise HTTPException(status_code=409, detail={
            "code": "MLAPI_NOT_SUPPORTED",
            "mlapi_code": -103,
            "message": "speed not supported for this area",
            "function": "POST /mystic-light/speed",
        })
    if req.speed > area.max_speed:
        raise HTTPException(status_code=422, detail=[{
            "type": "value_error",
            "loc": ["body", "speed"],
            "msg": f"speed {req.speed} exceeds max_speed={area.max_speed}",
        }])
    await ctrl.set_speed(req.type, req.index, req.speed)
    return Response(status_code=202)
