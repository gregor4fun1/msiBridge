"""MysticLightController — async wrapper around RegistryBackend.

The backend talks to MSI Center's registry path (synchronous, not
thread-safe), so all backend calls run on a single-worker executor and
concurrent HTTP requests serialise behind an asyncio.Lock. The registry
is the source of truth for live state; the controller holds only the area
inventory (PerAreaSpec list) discovered at init.
"""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from msi_bridge.errors import (
    MLAPI_DEVICE_NOT_FOUND,
    MLAPI_INVALID_ARGUMENT,
    MLAPI_NOT_INITIALIZED,
    MLAPI_NOT_SUPPORTED,
    MLAPIStatusError,
)
from msi_bridge.models import LedAreaInfo, LedAreaState, RGB
from msi_bridge.sdk.registry_backend import AreaWrite, RegistryBackend
from msi_bridge.sdk.support_db import PerAreaSpec

logger = logging.getLogger("msi_bridge.controller")


class MysticLightController:
    def __init__(self, **backend_kwargs: Any) -> None:
        self._backend = RegistryBackend(**backend_kwargs)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="registry")
        self._lock = asyncio.Lock()
        self._areas: list[PerAreaSpec] = []
        self._area_index: dict[tuple[str, int], PerAreaSpec] = {}
        self.control_events: asyncio.Queue[dict] = asyncio.Queue()
        self._recovery_in_progress = False
        self._recovery_attempts = 0

    # ---- properties ----
    @property
    def initialized(self) -> bool:
        return self._backend.initialized

    @property
    def init_error(self) -> str | None:
        return self._backend.init_error

    @property
    def areas(self) -> list[PerAreaSpec]:
        return list(self._areas)

    def get_area(self, type_: str, index: int) -> PerAreaSpec | None:
        return self._area_index.get((type_, index))

    def invalidate_style_cache(self) -> None:
        # No cache in the registry backend; kept for ws.py compatibility.
        return None

    # ---- lifecycle ----
    async def initialize(self) -> None:
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(self._executor, self._backend.initialize)
        self._areas = self._backend.discovered_areas
        self._area_index = {a.key: a for a in self._areas}
        if self.initialized:
            logger.info("controller initialised: %d areas", len(self._areas))
        else:
            logger.warning("controller degraded: %s", self.init_error)

    async def release(self) -> None:
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(self._executor, self._backend.release)
        finally:
            self._executor.shutdown(wait=True)

    # ---- helpers ----
    async def _call(self, fn, *args, **kwargs) -> Any:
        loop = asyncio.get_running_loop()
        if kwargs:
            return await loop.run_in_executor(self._executor, lambda: fn(*args, **kwargs))
        return await loop.run_in_executor(self._executor, fn, *args)

    def _require_initialized(self, function: str) -> None:
        if not self.initialized:
            raise MLAPIStatusError(MLAPI_NOT_INITIALIZED, function=function,
                                   message=self.init_error or "backend not initialized")

    def _resolve(self, type_: str, index: int, function: str) -> PerAreaSpec:
        spec = self._area_index.get((type_, index))
        if spec is None:
            raise MLAPIStatusError(MLAPI_DEVICE_NOT_FOUND, function=function,
                                   message=f"Unknown area ({type_}, {index})")
        return spec

    def _mode_index(self, spec: PerAreaSpec, style: str, function: str) -> int:
        idx = spec.mode_index_for(style)
        if idx is None:
            raise MLAPIStatusError(MLAPI_NOT_SUPPORTED, function=function,
                                   message=f"Unsupported style {style!r}. "
                                           f"Supported: {list(spec.supported_modes)}")
        return idx

    # ---- setters ----
    async def set_color(self, type_: str, index: int, r: int, g: int, b: int) -> None:
        self._require_initialized("set_color")
        spec = self._resolve(type_, index, "set_color")
        static = spec.static_mode_index
        if static is None:
            raise MLAPIStatusError(MLAPI_NOT_SUPPORTED, function="set_color",
                                   message=f"area {type_}[{index}] has no static colour mode")
        async with self._lock:
            await self._call(self._backend.set_area, spec,
                             mode_index=static, r=r, g=g, b=b)

    async def set_style(self, type_: str, index: int, style: str) -> None:
        self._require_initialized("set_style")
        spec = self._resolve(type_, index, "set_style")
        idx = self._mode_index(spec, style, "set_style")
        async with self._lock:
            await self._call(self._backend.set_area, spec, mode_index=idx)

    async def set_brightness(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("set_brightness")
        spec = self._resolve(type_, index, "set_brightness")
        if spec.max_bright == 0 or not 0 <= level <= spec.max_bright:
            raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT, function="set_brightness",
                                   message=f"brightness {level} out of range 0..{spec.max_bright}")
        async with self._lock:
            await self._call(self._backend.set_area, spec, brightness=level)

    async def set_speed(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("set_speed")
        spec = self._resolve(type_, index, "set_speed")
        if not 0 <= level <= spec.max_speed:
            raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT, function="set_speed",
                                   message=f"speed {level} out of range 0..{spec.max_speed}")
        async with self._lock:
            await self._call(self._backend.set_area, spec, speed=level)

    async def set_per_led_frame(self, type_: str, index: int,
                                colors: list[tuple[int, int, int]]) -> None:
        raise MLAPIStatusError(MLAPI_NOT_SUPPORTED, function="set_per_led_frame",
                               message="per-LED frames are a Phase 3 feature")

    async def apply_bulk(self, items: list[dict]) -> list[dict]:
        """Validate every item, then apply atomically (one trigger). Returns a
        list of failure dicts; empty means success (caller writes nothing on
        non-empty)."""
        self._require_initialized("apply_bulk")
        failures: list[dict] = []
        writes: list[AreaWrite] = []
        for i, item in enumerate(items):
            type_, index = item.get("type"), item.get("index")
            spec = self._area_index.get((type_, index))
            if spec is None:
                failures.append({"index": i, "code": "AREA_NOT_FOUND",
                                 "message": f"unknown area ({type_}, {index})"})
                continue
            mode_index = None
            if item.get("mode") is not None:
                mi = spec.mode_index_for(str(item["mode"]))
                if mi is None:
                    failures.append({"index": i, "code": "MODE_NOT_SUPPORTED",
                                     "message": f"mode {item['mode']!r} not in {list(spec.supported_modes)}"})
                    continue
                mode_index = mi
            r, g, b = item.get("r"), item.get("g"), item.get("b")
            if (r is None) != (b is None) or (g is None) != (b is None):
                failures.append({"index": i, "code": "RGB_INCOMPLETE",
                                 "message": "r, g and b must be set together"})
                continue
            br = item.get("brightness")
            if br is not None and (spec.max_bright == 0 or not 0 <= br <= spec.max_bright):
                failures.append({"index": i, "code": "BRIGHTNESS_RANGE",
                                 "message": f"brightness {br} out of 0..{spec.max_bright}"})
                continue
            sp = item.get("speed")
            if sp is not None and not 0 <= sp <= spec.max_speed:
                failures.append({"index": i, "code": "SPEED_RANGE",
                                 "message": f"speed {sp} out of 0..{spec.max_speed}"})
                continue
            writes.append(AreaWrite(spec, mode_index=mode_index, r=r, g=g, b=b,
                                    brightness=br, speed=sp))
        if failures:
            return failures
        async with self._lock:
            await self._call(self._backend.apply_bulk, writes)
        return []

    # ---- reads ----
    async def read_live_state(self) -> list[LedAreaInfo]:
        if not self.initialized:
            return []
        async with self._lock:
            snap = await self._call(self._backend.live_state_snapshot)
        by_key = {(la.type, la.index): la for la in snap}
        out: list[LedAreaInfo] = []
        for spec in self._areas:
            la = by_key.get(spec.key)
            mode_index = la.mode_index if la else None
            mode_name = None
            if mode_index is not None and 0 <= mode_index < len(spec.supported_modes):
                mode_name = spec.supported_modes[mode_index]
            out.append(LedAreaInfo(
                type=spec.type, index=spec.index, display_name=spec.display_name,
                device_name=spec.device_name,
                supported_styles=list(spec.supported_modes),
                supported_modes=list(spec.supported_modes),
                led_names=[], max_bright=spec.max_bright, max_speed=spec.max_speed,
                static_style="Static" if spec.static_mode_index is not None else None,
                per_led_style=None,
                mode_index=mode_index, mode_name=mode_name,
                color=RGB(r=la.r, g=la.g, b=la.b) if la else None,
                brightness=la.brightness if la else None,
                speed=la.speed if la else None,
            ))
        return out

    async def get_state(self, type_: str, index: int) -> LedAreaState:
        self._require_initialized("get_state")
        spec = self._resolve(type_, index, "get_state")
        live = await self.read_live_state()
        info = next((i for i in live if i.type == type_ and i.index == index), None)
        if info is None or info.color is None:
            return LedAreaState(type=type_, index=index, color=RGB(r=0, g=0, b=0),
                                style=spec.supported_modes[0] if spec.supported_modes else "",
                                brightness=None, speed=None)
        return LedAreaState(type=type_, index=index, color=info.color,
                            style=info.mode_name or "", brightness=info.brightness,
                            speed=info.speed)

    # ---- recovery ----
    async def recover(self) -> bool:
        if self._recovery_in_progress:
            return False
        self._recovery_in_progress = True
        self._recovery_attempts += 1
        try:
            await self.initialize()
            return self.initialized
        finally:
            self._recovery_in_progress = False
