"""WebSocket endpoint and broadcaster for control_lost events."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError

from msi_bridge.errors import MLAPIStatusError
from msi_bridge.models import (
    LedAreaInfo,
    SetBrightnessRequest,
    SetColorRequest,
    SetSpeedRequest,
    SetStyleRequest,
)
from msi_bridge.sdk.controller import MysticLightController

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


async def _worker_loop(session: WsSession) -> None:
    while session.alive:
        await session.notify.wait()
        session.notify.clear()
        # Drain command queue (FIFO)
        while not session.cmd_queue.empty():
            cmd = session.cmd_queue.get_nowait()
            await _exec_command(session, cmd)
        # (Frame handling added in Task 23)


async def _reader_loop(session: WsSession) -> None:
    while True:
        msg = await session.socket.receive_json()
        ctype = msg.get("type")
        if ctype == "frame":
            # Filled in Task 23 — for now just queue as a non-frame command
            await session.socket.send_json({
                "type": "error", "req_id": msg.get("req_id"),
                "code": "NOT_IMPLEMENTED", "mlapi_code": 0,
                "message": "frame handling not enabled",
                "function": "WS:frame",
            })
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

    # Send hello
    await websocket.send_json({
        "type": "hello",
        "areas": [LedAreaInfo(**asdict(a)).model_dump() for a in ctrl.areas],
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
