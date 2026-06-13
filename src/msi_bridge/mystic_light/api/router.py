"""Aggregate router for the Mystic Light subsystem (mounted at /mystic-light)."""
from fastapi import APIRouter

from msi_bridge.mystic_light.api import allsync, devices, led, ws

router = APIRouter()
router.include_router(devices.router)
router.include_router(led.router)
router.include_router(allsync.router)
router.include_router(ws.router)
