import logging

from fastapi import APIRouter, Request, Response

from msi_bridge.mystic_light.models import AllSyncState, SetAllSyncRequest
from msi_bridge.mystic_light.sdk.controller import MysticLightController

logger = logging.getLogger("msi_bridge.api")

router = APIRouter()


def _ctrl(request: Request) -> MysticLightController:
    return request.app.state.controller


@router.get("/allsync", response_model=AllSyncState)
async def get_allsync(request: Request):
    return await _ctrl(request).get_allsync()


@router.post("/allsync", status_code=202)
async def post_allsync(req: SetAllSyncRequest, request: Request):
    logger.info("POST /mystic-light/allsync -> %s mode=%r", req.devices, req.mode)
    await _ctrl(request).set_allsync(req.devices, req.mode, req.params)
    return Response(status_code=202)


@router.delete("/allsync", status_code=202)
async def delete_allsync(request: Request):
    logger.info("DELETE /mystic-light/allsync")
    await _ctrl(request).disable_allsync()
    return Response(status_code=202)
