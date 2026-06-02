"""MysticLightController — single-thread-owned access to the MSI Mystic Light SDK."""
from __future__ import annotations

import asyncio
import ctypes
import logging
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from ctypes import c_uint32, c_void_p, pointer
from pathlib import Path
from typing import Any

# Note: out-parameters are passed as `pointer(...)` rather than `byref(...)`
# so that test fakes (which receive a Python POINTER object) can write to
# the underlying ctypes object via `.contents`. The performance difference
# is negligible for our call rates.

from comtypes import BSTR

from msi_bridge.errors import (
    MLAPI_OK,
    MLAPIStatusError,
    SdkNotInitializedError,
    raise_for_status,
)
from msi_bridge.models import LedAreaState, RGB
from msi_bridge.sdk.bindings import apply_bindings
from msi_bridge.sdk.safearray import (
    bstr_safearray_to_list,
    destroy_safearray,
    list_to_bstr_safearray,
)
from msi_bridge.sdk.style_picker import (
    PER_LED_PREFERENCE,
    STATIC_PREFERENCE,
    LedArea,
    pick_style,
)

logger = logging.getLogger("msi_bridge.controller")


class MysticLightController:
    def __init__(
        self,
        dll_path: Path | None,
        *,
        dll_override: Any = None,
    ) -> None:
        """`dll_path` is the absolute path to MysticLight_SDK_x64.dll.

        `dll_override` (test-only) bypasses CDLL loading and uses the supplied
        object as the DLL — its attribute access must look like a CDLL.
        """
        self._dll_path = dll_path
        self._dll_override = dll_override
        self._dll: Any = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="mlapi")
        self._lock = asyncio.Lock()
        self._areas: list[LedArea] = []
        self._area_index: dict[tuple[str, int], LedArea] = {}
        self._style_cache: dict[tuple[str, int], str] = {}
        self._callback_ref: Any = None
        self._init_error: str | None = None
        self.control_events: asyncio.Queue[dict] = asyncio.Queue()

    # ------------------------------------------------------------------ properties

    @property
    def areas(self) -> list[LedArea]:
        return list(self._areas)

    @property
    def initialized(self) -> bool:
        return self._dll is not None and self._init_error is None

    @property
    def init_error(self) -> str | None:
        return self._init_error

    def get_area(self, type_: str, index: int) -> LedArea | None:
        return self._area_index.get((type_, index))

    def invalidate_style_cache(self) -> None:
        self._style_cache.clear()

    # ------------------------------------------------------------------ lifecycle

    async def initialize(self) -> None:
        try:
            await self._load_dll()
            rc = await self._call(self._dll.MLAPI_Initialize)
            raise_for_status(rc, function="MLAPI_Initialize")
            self._install_notify_callback()
            await self._build_inventory()
            logger.info("SDK initialised: %d areas", len(self._areas))
        except Exception as e:
            self._init_error = f"{type(e).__name__}: {e}"
            logger.exception("SDK init failed")

    async def release(self) -> None:
        try:
            if self._dll is not None:
                try:
                    await self._call(self._dll.MLAPI_Release)
                except Exception:
                    logger.exception("MLAPI_Release failed")
        finally:
            self._executor.shutdown(wait=True)
            self._dll = None

    # ------------------------------------------------------------------ helpers

    async def _load_dll(self) -> None:
        if self._dll_override is not None:
            self._dll = self._dll_override
            # Override is responsible for behaving like an apply_bindings'd CDLL.
            return
        if self._dll_path is None or not self._dll_path.exists():
            raise SdkNotInitializedError(
                f"DLL not found at {self._dll_path}"
            )
        loop = asyncio.get_running_loop()
        dll = await loop.run_in_executor(
            self._executor, ctypes.CDLL, str(self._dll_path)
        )
        apply_bindings(dll)
        self._dll = dll

    async def _call(self, fn, *args) -> int:
        """Run a single SDK function on the worker thread, return its int rc."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, fn, *args)

    def _require_initialized(self, function: str) -> None:
        if not self.initialized:
            raise MLAPIStatusError(
                -4,
                function=function,
                message=self._init_error or "SDK not initialized",
            )

    def _install_notify_callback(self) -> None:
        from msi_bridge.sdk.bindings import CALLBACK_TYPE
        from datetime import datetime, timezone

        loop = asyncio.get_running_loop()
        queue = self.control_events

        def _cb() -> None:
            try:
                loop.call_soon_threadsafe(
                    queue.put_nowait,
                    {"type": "control_lost",
                     "ts": datetime.now(timezone.utc).isoformat()},
                )
            except RuntimeError:
                # Loop is closed during shutdown
                pass

        self._callback_ref = CALLBACK_TYPE(_cb)
        self._dll.MLAPI_MysticLightControlNotify(self._callback_ref)

    async def _build_inventory(self) -> None:
        # 1) Enumerate devices
        p_types = c_void_p()
        p_counts = c_void_p()
        rc = await self._call(
            self._dll.MLAPI_GetDeviceInfo, pointer(p_types), pointer(p_counts)
        )
        raise_for_status(rc, function="MLAPI_GetDeviceInfo")
        types = bstr_safearray_to_list(p_types)
        counts = [int(c) for c in bstr_safearray_to_list(p_counts)]
        destroy_safearray(p_types)
        destroy_safearray(p_counts)

        for type_, count in zip(types, counts):
            # 2) Get per-area led_names grouped by area index
            p_ledname = c_void_p()
            rc = await self._call(
                self._dll.MLAPI_GetLedName, BSTR(type_), pointer(p_ledname)
            )
            raise_for_status(rc, function="MLAPI_GetLedName")
            names_raw = bstr_safearray_to_list(p_ledname)
            destroy_safearray(p_ledname)
            grouped: dict[int, list[str]] = defaultdict(list)
            for s in names_raw:
                area_idx_str, _, led_name = s.partition(":")
                grouped[int(area_idx_str)].append(led_name)

            # 3) Get device name (use the first one from GetDeviceNameEx for idx=0)
            dev_name = BSTR()
            rc = await self._call(
                self._dll.MLAPI_GetDeviceNameEx,
                BSTR(type_), c_uint32(0), pointer(dev_name),
            )
            device_name = dev_name.value or type_
            if rc != MLAPI_OK:
                device_name = type_

            for idx in range(count):
                # 4) Per-area info: display_name + supported_styles
                p_name = BSTR()
                p_styles = c_void_p()
                rc = await self._call(
                    self._dll.MLAPI_GetLedInfo,
                    BSTR(type_), c_uint32(idx),
                    pointer(p_name), pointer(p_styles),
                )
                raise_for_status(rc, function="MLAPI_GetLedInfo")
                display = p_name.value or f"{type_}[{idx}]"
                styles = bstr_safearray_to_list(p_styles)
                destroy_safearray(p_styles)

                # 5) Max bright/speed (may be NOT_SUPPORTED → treat as 0)
                max_b = await self._safe_get_max(type_, idx, "MLAPI_GetLedMaxBright")
                max_s = await self._safe_get_max(type_, idx, "MLAPI_GetLedMaxSpeed")

                area = LedArea(
                    type=type_, index=idx,
                    display_name=display, device_name=device_name,
                    supported_styles=styles,
                    led_names=grouped.get(idx, []),
                    max_bright=max_b, max_speed=max_s,
                    static_style=pick_style(styles, STATIC_PREFERENCE),
                    per_led_style=pick_style(styles, PER_LED_PREFERENCE),
                )
                self._areas.append(area)
                self._area_index[area.key] = area

    async def _safe_get_max(self, type_: str, index: int, fn_name: str) -> int:
        out = c_uint32(0)
        fn = getattr(self._dll, fn_name)
        rc = await self._call(fn, BSTR(type_), c_uint32(index), pointer(out))
        if rc == MLAPI_OK:
            return int(out.value)
        return 0  # NOT_SUPPORTED → expose as 0

    async def set_style(self, type_: str, index: int, style: str) -> None:
        self._require_initialized("MLAPI_SetLedStyle")
        async with self._lock:
            rc = await self._call(
                self._dll.MLAPI_SetLedStyle,
                BSTR(type_), c_uint32(index), BSTR(style),
            )
            raise_for_status(rc, function="MLAPI_SetLedStyle")
            self._style_cache[(type_, index)] = style

    async def _ensure_style(self, type_: str, index: int, required: str) -> None:
        key = (type_, index)
        if self._style_cache.get(key) == required:
            return
        rc = await self._call(
            self._dll.MLAPI_SetLedStyle,
            BSTR(type_), c_uint32(index), BSTR(required),
        )
        raise_for_status(rc, function="MLAPI_SetLedStyle")
        self._style_cache[key] = required

    async def set_per_led_frame(
        self,
        type_: str,
        index: int,
        colors: list[tuple[int, int, int]],
    ) -> None:
        self._require_initialized("MLAPI_SetLedColorsSync")
        async with self._lock:
            area = self._area_index.get((type_, index))
            if area is None:
                raise MLAPIStatusError(
                    -102, function="MLAPI_SetLedColorsSync",
                    message=f"Unknown area ({type_}, {index})",
                )
            if area.per_led_style is None:
                raise MLAPIStatusError(
                    -103, function="MLAPI_SetLedColorsSync",
                    message="per-LED control not supported for this area",
                )
            if len(colors) != len(area.led_names):
                raise MLAPIStatusError(
                    -101, function="MLAPI_SetLedColorsSync",
                    message=f"expected {len(area.led_names)} LEDs, got {len(colors)}",
                )
            await self._ensure_style(type_, index, area.per_led_style)

            led_names_sa = list_to_bstr_safearray(area.led_names)
            n = len(colors)
            r_arr = (c_uint32 * n)(*[c[0] for c in colors])
            g_arr = (c_uint32 * n)(*[c[1] for c in colors])
            b_arr = (c_uint32 * n)(*[c[2] for c in colors])

            try:
                # SetLedColorsSync takes SAFEARRAY** — pass a pointer to the
                # c_void_p holding the SAFEARRAY pointer. The DLL only reads,
                # so pointer vs byref both work; using pointer for consistency.
                sa_ptr = c_void_p(led_names_sa.value)
                rc = await self._call(
                    self._dll.MLAPI_SetLedColorsSync,
                    BSTR(type_),
                    pointer(sa_ptr),
                    r_arr, g_arr, b_arr,
                )
                raise_for_status(rc, function="MLAPI_SetLedColorsSync")
            finally:
                destroy_safearray(led_names_sa)

    async def set_color(self, type_: str, index: int, r: int, g: int, b: int) -> None:
        self._require_initialized("MLAPI_SetLedColor")
        async with self._lock:
            area = self._area_index.get((type_, index))
            if area is None:
                raise MLAPIStatusError(
                    -102, function="MLAPI_SetLedColor",
                    message=f"Unknown area ({type_}, {index})",
                )
            if area.static_style is None:
                raise MLAPIStatusError(
                    -103, function="MLAPI_SetLedColor",
                    message="no static style available for this area",
                )
            await self._ensure_style(type_, index, area.static_style)
            rc = await self._call(
                self._dll.MLAPI_SetLedColor,
                BSTR(type_), c_uint32(index), c_uint32(r), c_uint32(g), c_uint32(b),
            )
            raise_for_status(rc, function="MLAPI_SetLedColor")

    async def set_brightness(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("MLAPI_SetLedBright")
        async with self._lock:
            area = self._area_index.get((type_, index))
            if area is None:
                raise MLAPIStatusError(-102, function="MLAPI_SetLedBright",
                                        message=f"Unknown area ({type_}, {index})")
            if area.max_bright == 0:
                raise MLAPIStatusError(-103, function="MLAPI_SetLedBright",
                                        message="brightness not supported")
            rc = await self._call(
                self._dll.MLAPI_SetLedBright,
                BSTR(type_), c_uint32(index), c_uint32(level),
            )
            raise_for_status(rc, function="MLAPI_SetLedBright")

    async def set_speed(self, type_: str, index: int, level: int) -> None:
        self._require_initialized("MLAPI_SetLedSpeed")
        async with self._lock:
            area = self._area_index.get((type_, index))
            if area is None:
                raise MLAPIStatusError(-102, function="MLAPI_SetLedSpeed",
                                        message=f"Unknown area ({type_}, {index})")
            if area.max_speed == 0:
                raise MLAPIStatusError(-103, function="MLAPI_SetLedSpeed",
                                        message="speed not supported")
            rc = await self._call(
                self._dll.MLAPI_SetLedSpeed,
                BSTR(type_), c_uint32(index), c_uint32(level),
            )
            raise_for_status(rc, function="MLAPI_SetLedSpeed")

    async def get_state(self, type_: str, index: int) -> LedAreaState:
        self._require_initialized("MLAPI_GetLedColor")
        async with self._lock:
            area = self._area_index.get((type_, index))
            if area is None:
                raise MLAPIStatusError(-102, function="get_state",
                                        message=f"Unknown area ({type_}, {index})")
            # Color
            r = c_uint32()
            g = c_uint32()
            b = c_uint32()
            rc = await self._call(
                self._dll.MLAPI_GetLedColor,
                BSTR(type_), c_uint32(index),
                pointer(r), pointer(g), pointer(b),
            )
            raise_for_status(rc, function="MLAPI_GetLedColor")
            # Style
            style_bs = BSTR()
            rc = await self._call(
                self._dll.MLAPI_GetLedStyle,
                BSTR(type_), c_uint32(index), pointer(style_bs),
            )
            raise_for_status(rc, function="MLAPI_GetLedStyle")
            # Brightness (None if unsupported)
            bright: int | None = None
            if area.max_bright > 0:
                bv = c_uint32()
                rc = await self._call(
                    self._dll.MLAPI_GetLedBright,
                    BSTR(type_), c_uint32(index), pointer(bv),
                )
                if rc == MLAPI_OK:
                    bright = int(bv.value)
            # Speed (None if unsupported)
            speed: int | None = None
            if area.max_speed > 0:
                sv = c_uint32()
                rc = await self._call(
                    self._dll.MLAPI_GetLedSpeed,
                    BSTR(type_), c_uint32(index), pointer(sv),
                )
                if rc == MLAPI_OK:
                    speed = int(sv.value)
            return LedAreaState(
                type=type_, index=index,
                color=RGB(r=int(r.value), g=int(g.value), b=int(b.value)),
                style=style_bs.value or "",
                brightness=bright,
                speed=speed,
            )
