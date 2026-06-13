"""WebSocket endpoint and broadcaster for control_lost events."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from msi_bridge.mystic_light.errors import MLAPIStatusError
from msi_bridge.mystic_light.models import (
    SetBrightnessRequest,
    SetColorRequest,
    SetSpeedRequest,
    SetStyleRequest,
)
from msi_bridge.mystic_light.sdk.controller import MysticLightController

logger = logging.getLogger("msi_bridge.ws")
router = APIRouter()


class WsSession:
    def __init__(self, socket: WebSocket, ctrl: MysticLightController) -> None:
        self.socket = socket
        self.ctrl = ctrl
        # Non-frame commands FIFO
        self.cmd_queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        # Latest-wins per-area frame slot
        self.pending_frame: dict[tuple[str, int], dict[str, Any]] = {}
        self.notify = asyncio.Event()
        self.alive = True


class WsBroadcaster:
    def __init__(self) -> None:
        self._sessions: set[WsSession] = set()
        self._lock = asyncio.Lock()

    async def add(self, s: WsSession) -> None:
        async with self._lock:
            self._sessions.add(s)

    async def remove(self, s: WsSession) -> None:
        async with self._lock:
            self._sessions.discard(s)

    async def run_forever(self, controller: MysticLightController) -> None:
        try:
            while True:
                event = await controller.control_events.get()
                if event.get("type") == "control_lost":
                    controller.invalidate_style_cache()
                await self._broadcast(event)
        except asyncio.CancelledError:
            return

    async def _broadcast(self, msg: dict) -> None:
        async with self._lock:
            sessions = list(self._sessions)
        for s in sessions:
            try:
                await s.socket.send_json(msg)
            except Exception:
                # next disconnect cycle will clean it up
                pass


async def _exec_command(session: WsSession, cmd: dict[str, Any]) -> None:
    """Run a non-frame command and send ack/error."""
    req_id = cmd.get("req_id")
    ctype = cmd.get("type")
    try:
        if ctype == "ping":
            await session.socket.send_json({"type": "pong", "req_id": req_id})
            return
        if ctype == "color":
            req = SetColorRequest(**{**cmd.get("area", {}), "r": cmd.get("r"),
                                      "g": cmd.get("g"), "b": cmd.get("b")})
            await session.ctrl.set_color(req.type, req.index, req.r, req.g, req.b)
        elif ctype == "style":
            req = SetStyleRequest(**{**cmd.get("area", {}), "style": cmd.get("style")})
            await session.ctrl.set_style(req.type, req.index, req.style)
        elif ctype == "brightness":
            req = SetBrightnessRequest(**{**cmd.get("area", {}), "level": cmd.get("level")})
            await session.ctrl.set_brightness(req.type, req.index, req.level)
        elif ctype == "speed":
            req = SetSpeedRequest(**{**cmd.get("area", {}), "speed": cmd.get("speed")})
            await session.ctrl.set_speed(req.type, req.index, req.speed)
        else:
            raise ValueError(f"unknown command type: {ctype!r}")
        await session.socket.send_json({"type": "ack", "req_id": req_id})
    except ValidationError as ve:
        await session.socket.send_json({
            "type": "error", "req_id": req_id,
            "code": "VALIDATION_ERROR", "mlapi_code": 0,
            "message": str(ve), "function": f"WS:{ctype}",
        })
    except MLAPIStatusError as me:
        await session.socket.send_json({
            "type": "error", "req_id": req_id,
            "code": me.name, "mlapi_code": me.code,
            "message": me.message, "function": me.function,
        })
    except Exception as e:
        await session.socket.send_json({
            "type": "error", "req_id": req_id,
            "code": "INTERNAL", "mlapi_code": 0,
            "message": str(e), "function": f"WS:{ctype}",
        })


async def _exec_frame(session: WsSession, cmd: dict[str, Any]) -> None:
    req_id = cmd.get("req_id")
    area = cmd.get("area") or {}
    type_ = area.get("type")
    idx = area.get("index")
    leds = cmd.get("leds") or []
    try:
        if not isinstance(leds, list) or not all(
            isinstance(t, list) and len(t) == 3
            and all(isinstance(v, int) and 0 <= v <= 255 for v in t)
            for t in leds
        ):
            raise ValueError("leds must be list of [r,g,b] with 0..255 ints")
        colors = [tuple(t) for t in leds]
        await session.ctrl.set_per_led_frame(type_, idx, colors)
        await session.socket.send_json({"type": "ack", "req_id": req_id})
    except MLAPIStatusError as me:
        await session.socket.send_json({
            "type": "error", "req_id": req_id,
            "code": me.name, "mlapi_code": me.code,
            "message": me.message, "function": me.function,
        })
    except Exception as e:
        await session.socket.send_json({
            "type": "error", "req_id": req_id,
            "code": "VALIDATION_ERROR", "mlapi_code": 0,
            "message": str(e), "function": "WS:frame",
        })


async def _worker_loop(session: WsSession) -> None:
    while session.alive:
        await session.notify.wait()
        session.notify.clear()
        # 1) Drain FIFO commands
        while not session.cmd_queue.empty():
            cmd = session.cmd_queue.get_nowait()
            await _exec_command(session, cmd)
        # 2) Drain per-area pending frames (latest-wins)
        for key in list(session.pending_frame.keys()):
            cmd = session.pending_frame.pop(key, None)
            if cmd is None:
                continue
            await _exec_frame(session, cmd)


async def _reader_loop(session: WsSession) -> None:
    while True:
        msg = await session.socket.receive_json()
        ctype = msg.get("type")
        if ctype == "frame":
            area = msg.get("area") or {}
            type_ = area.get("type")
            idx = area.get("index")
            if not isinstance(type_, str) or not isinstance(idx, int):
                await session.socket.send_json({
                    "type": "error", "req_id": msg.get("req_id"),
                    "code": "VALIDATION_ERROR", "mlapi_code": 0,
                    "message": "frame.area must have type:str and index:int",
                    "function": "WS:frame",
                })
                continue
            session.pending_frame[(type_, idx)] = msg
            session.notify.set()
            continue
        await session.cmd_queue.put(msg)
        session.notify.set()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    ctrl: MysticLightController = websocket.app.state.controller
    broadcaster: WsBroadcaster = websocket.app.state.broadcaster

    session = WsSession(websocket, ctrl)
    await broadcaster.add(session)

    # Send hello with the live area snapshot
    await websocket.send_json({
        "type": "hello",
        "areas": [a.model_dump() for a in await ctrl.read_live_state()],
    })

    worker = asyncio.create_task(_worker_loop(session))
    try:
        await _reader_loop(session)
    except WebSocketDisconnect:
        pass
    finally:
        session.alive = False
        session.notify.set()
        worker.cancel()
        await broadcaster.remove(session)
