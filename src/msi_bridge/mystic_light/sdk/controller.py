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
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from msi_bridge.mystic_light.errors import (
    MLAPI_DEVICE_NOT_FOUND,
    MLAPI_INVALID_ARGUMENT,
    MLAPI_NOT_INITIALIZED,
    MLAPI_NOT_SUPPORTED,
    MLAPIStatusError,
)
from msi_bridge.mystic_light.models import AllSyncState, LedAreaInfo, LedAreaState, RGB
from msi_bridge.mystic_light.sdk import allsync, subparams
from msi_bridge.mystic_light.sdk.registry_backend import AreaWrite, RegistryBackend
from msi_bridge.mystic_light.sdk.support_db import PerAreaSpec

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
        self._desired: dict[tuple[str, int], dict] = {}
        self._pacer_event = asyncio.Event()
        self._last_apply: dict | None = None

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

    @property
    def last_apply(self) -> dict | None:
        return self._last_apply

    @property
    def pending(self) -> int:
        return len(self._desired)

    def _enqueue(self, key: tuple[str, int], *, params: dict | None = None,
                 **fields: Any) -> None:
        cur = self._desired.setdefault(key, {})
        cur.update({k: v for k, v in fields.items() if v is not None})
        if params:
            cur.setdefault("_params", {}).update(params)
        self._pacer_event.set()

    def _build_write(self, key: tuple[str, int], fields: dict) -> AreaWrite:
        spec = self._area_index[key]
        return AreaWrite(spec, mode_index=fields.get("mode_index"),
                         r=fields.get("r"), g=fields.get("g"), b=fields.get("b"),
                         brightness=fields.get("brightness"), speed=fields.get("speed"))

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
        self._enqueue(spec.key, mode_index=static, r=r, g=g, b=b)

    async def set_style(self, type_: str, index: int, style: str,
                        params: dict | None = None) -> None:
        self._require_initialized("set_style")
        spec = self._resolve(type_, index, "set_style")
        idx = self._mode_index(spec, style, "set_style")
        param_writes = None
        if params:
            style_id = spec.supported_mode_ids[idx]
            try:
                param_writes = subparams.encode_params(spec, style_id, params)
            except subparams.ParamError as e:
                raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT, function="set_style",
                                       message=str(e)) from e
        self._enqueue(spec.key, mode_index=idx, params=param_writes)

    async def set_brightness(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("set_brightness")
        spec = self._resolve(type_, index, "set_brightness")
        if spec.max_bright == 0 or not 0 <= level <= spec.max_bright:
            raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT, function="set_brightness",
                                   message=f"brightness {level} out of range 0..{spec.max_bright}")
        self._enqueue(spec.key, brightness=level)

    async def set_speed(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("set_speed")
        spec = self._resolve(type_, index, "set_speed")
        if not 0 <= level <= spec.max_speed:
            raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT, function="set_speed",
                                   message=f"speed {level} out of range 0..{spec.max_speed}")
        self._enqueue(spec.key, speed=level)

    async def set_per_led_frame(self, type_: str, index: int,
                                colors: list[tuple[int, int, int]]) -> None:
        raise MLAPIStatusError(MLAPI_NOT_SUPPORTED, function="set_per_led_frame",
                               message="per-LED frames are a Phase 3 feature")

    # ---- All-Sync ----
    def _validate_allsync(self, device_ids: list[str], mode: str,
                          params: dict | None) -> None:
        m = allsync.MODE_BY_NAME.get(mode)
        if m is None:
            raise MLAPIStatusError(
                MLAPI_INVALID_ARGUMENT, function="set_allsync",
                message=f"unknown All-Sync mode {mode!r}; "
                        f"supported: {[x.name for x in allsync.MODES]}")
        known = {s.type for s in self._areas}
        for did in device_ids:
            if did not in known:
                raise MLAPIStatusError(
                    MLAPI_INVALID_ARGUMENT, function="set_allsync",
                    message=f"unknown device {did!r}; known: {sorted(known)}")
        # Reject params that the mode doesn't accept (e.g. cpu_temp on Steady, or
        # any param on a no-param mode like Off/Wave/ColorCycle) -> 422.
        allowed = {m.param} if m.param is not None else set()
        for key in (params or {}):
            if key not in allowed:
                raise MLAPIStatusError(
                    MLAPI_INVALID_ARGUMENT, function="set_allsync",
                    message=f"param {key!r} not accepted by mode {mode!r}; "
                            f"accepted: {sorted(allowed)}")
        if m.param is not None:
            value = (params or {}).get(m.param, allsync.param_default(m.param))
            try:
                allsync.encode_param(m.param, value)   # validate shape/range
            except allsync.AllSyncParamError as e:
                raise MLAPIStatusError(MLAPI_INVALID_ARGUMENT,
                                       function="set_allsync", message=str(e)) from e

    async def set_allsync(self, device_ids: list[str], mode: str,
                          params: dict | None) -> None:
        self._require_initialized("set_allsync")
        self._validate_allsync(device_ids, mode, params)
        await self._call(self._backend.set_allsync, device_ids, mode, params)

    async def get_allsync(self) -> AllSyncState:
        self._require_initialized("get_allsync")
        state = await self._call(self._backend.read_allsync)
        return AllSyncState(**state)

    async def disable_allsync(self) -> None:
        self._require_initialized("disable_allsync")
        await self._call(self._backend.disable_allsync)

    async def apply_bulk(self, items: list[dict]) -> list[dict]:
        """Validate every item, then apply atomically (one trigger). Returns a
        list of failure dicts; empty means success (caller writes nothing on
        non-empty)."""
        self._require_initialized("apply_bulk")
        failures: list[dict] = []
        writes: list[AreaWrite] = []
        accepted_params: list[dict | None] = []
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
            param_writes = None
            params = item.get("params")
            if params:
                if mode_index is None:
                    failures.append({"index": i, "code": "PARAMS_NEED_MODE",
                                     "message": "params require 'mode' in the same item"})
                    continue
                style_id = spec.supported_mode_ids[mode_index]
                try:
                    param_writes = subparams.encode_params(spec, style_id, params)
                except subparams.ParamError as e:
                    failures.append({"index": i, "code": "PARAM_INVALID",
                                     "message": str(e)})
                    continue
            writes.append(AreaWrite(spec, mode_index=mode_index, r=r, g=g, b=b,
                                    brightness=br, speed=sp))
            accepted_params.append(param_writes)
        if failures:
            return failures
        for w, pw in zip(writes, accepted_params):
            self._enqueue(w.spec.key, mode_index=w.mode_index, r=w.r, g=w.g, b=w.b,
                          brightness=w.brightness, speed=w.speed, params=pw)
        return []

    # ---- pacer ----
    async def _drain_pending(self) -> None:
        # Apply the latest desired state. apply_bulk already paces us: it writes
        # SettingData + ML_UI_Apply and waits for LEDKeeper2's ack
        # (ML_UI_Apply -> False, ~130 ms) before returning. Rapid writes that
        # arrive during an apply coalesce into _desired and are picked up on the
        # next loop iteration. No fixed SyncMode wait — the ack is the signal.
        if not self.initialized or not self._desired:
            return
        async with self._lock:
            if not self._desired:
                return
            snapshot = dict(self._desired)
            self._desired.clear()
            writes = []
            extra: dict[str, str] = {}
            for k, f in snapshot.items():
                if k not in self._area_index:
                    continue
                writes.append(self._build_write(k, f))
                extra.update(f.get("_params", {}))
            try:
                await self._call(self._backend.apply_bulk, writes, extra)
                self._last_apply = {"ok": True, "error": None,
                                    "at": time.time(), "areas": len(writes)}
            except Exception as e:  # never let an apply error kill the pacer
                msg = getattr(e, "message", None) or str(e)
                self._last_apply = {"ok": False,
                                    "error": f"{type(e).__name__}: {msg}",
                                    "at": time.time(), "areas": len(writes)}
                logger.exception("pacer apply failed")

    async def run_pacer(self) -> None:
        while True:
            try:
                await self._pacer_event.wait()
                self._pacer_event.clear()
                await self._drain_pending()
            except asyncio.CancelledError:
                return
            except Exception:  # a bug in drain must not kill the pacer loop
                logger.exception("pacer loop error; continuing")

    # ---- reads ----
    async def read_live_state(self) -> list[LedAreaInfo]:
        if not self.initialized:
            return []
        async with self._lock:
            snap = await self._call(self._backend.live_state_snapshot)
            param_state = await self._call(self._backend.read_param_state, self._areas)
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
                params_by_mode=subparams.params_by_mode(spec),
                current_params=param_state.get(spec.key),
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
