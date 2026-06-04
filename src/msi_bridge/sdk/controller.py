"""MysticLightController -- async wrapper around NativeHidBackend.

The backend is synchronous and not thread-safe, so all SDK calls run on a
single ThreadPoolExecutor worker and concurrent HTTP requests serialise
behind an asyncio.Lock.

The bridge exposes every UI-level LED area for the detected board as a
separate area (MSI_MB[0..N-1]). The native HID protocol applies the full
(mode + colour + brightness + speed) settings on every commit, so we
keep an in-memory cache of the last applied values per area and
read-modify-write on each call.
"""
from __future__ import annotations

import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Any

from msi_bridge.errors import MLAPIStatusError
from msi_bridge.models import LedAreaState, RGB
from msi_bridge.sdk.native_hid_backend import (
    NativeHidBackend,
    areas_for_board,
)
from msi_bridge.sdk.native_hid_protocol import (
    BRIGHTNESS_MAX,
    COLOR_SELECTION_USER,
    LIGHTING_MODES,
    SPEED_MAX,
)
from msi_bridge.sdk.style_picker import LedArea

logger = logging.getLogger("msi_bridge.controller")

SUPPORTED_STYLES = list(LIGHTING_MODES.keys())


@dataclass
class _AreaState:
    """Cached settings for a single area, used to read-modify-write."""
    mode: str = "NoAnimation"
    r: int = 255
    g: int = 255
    b: int = 255
    brightness: int = BRIGHTNESS_MAX  # 10 (100%)
    speed: int = 1                    # Medium
    color_selection: int = COLOR_SELECTION_USER

    def as_state(self, type_: str, index: int) -> LedAreaState:
        return LedAreaState(
            type=type_, index=index,
            color=RGB(r=self.r, g=self.g, b=self.b),
            style=self.mode,
            brightness=self.brightness,
            speed=self.speed,
        )


class MysticLightController:
    """Async wrapper around NativeHidBackend with per-area state caching."""

    def __init__(self, board_pid: int | None = None) -> None:
        self._backend = NativeHidBackend(board_pid=board_pid)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="native_hid")
        self._lock = asyncio.Lock()
        self._init_error: str | None = None
        self._areas: list[LedArea] = []
        self._area_index: dict[tuple[str, int], LedArea] = {}
        # Maps area key -> (raw enum byte list, cached state). A UI-level area
        # like "PCH" may correspond to multiple hardware bytes that get
        # written together in one apply.
        self._area_value: dict[tuple[str, int], list[int]] = {}
        self._state: dict[tuple[str, int], _AreaState] = {}
        self.control_events: asyncio.Queue[dict] = asyncio.Queue()
        self._recovery_in_progress = False
        self._recovery_attempts = 0

    # ---------------- properties ----------------

    @property
    def initialized(self) -> bool:
        return self._backend.initialized and self._init_error is None

    @property
    def init_error(self) -> str | None:
        return self._init_error

    @property
    def areas(self) -> list[LedArea]:
        return list(self._areas)

    def get_area(self, type_: str, index: int) -> LedArea | None:
        return self._area_index.get((type_, index))

    def invalidate_style_cache(self) -> None:
        for st in self._state.values():
            st.mode = "NoAnimation"

    # ---------------- lifecycle ----------------

    async def initialize(self) -> None:
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(self._executor, self._backend.initialize)
        except Exception as e:
            self._init_error = f"{type(e).__name__}: {e}"
            logger.exception("Native HID backend init failed")
            return

        board_pid = self._backend.board_pid
        assert board_pid is not None, "board_pid must be set after successful initialize()"
        device_name = f"MSI MS-{board_pid:04X}"
        for idx, (area_bytes, area_name) in enumerate(areas_for_board(board_pid)):
            area = LedArea(
                type="MSI_MB",
                index=idx,
                display_name=area_name,
                device_name=device_name,
                supported_styles=SUPPORTED_STYLES,
                led_names=[],
                max_bright=BRIGHTNESS_MAX,
                max_speed=SPEED_MAX,
                static_style="NoAnimation",
                per_led_style=None,
            )
            self._areas.append(area)
            self._area_index[area.key] = area
            self._area_value[area.key] = list(area_bytes)
            self._state[area.key] = _AreaState()
        logger.info(
            "controller initialised: %d areas, board PID=0x%04X",
            len(self._areas), board_pid,
        )

    async def release(self) -> None:
        try:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(self._executor, self._backend.release)
        finally:
            self._executor.shutdown(wait=True)

    # ---------------- helpers ----------------

    async def _call(self, fn, *args, **kwargs) -> Any:
        loop = asyncio.get_running_loop()
        # ThreadPoolExecutor.submit doesn't accept kwargs through
        # loop.run_in_executor; wrap them in a lambda.
        if kwargs:
            return await loop.run_in_executor(
                self._executor, lambda: fn(*args, **kwargs),
            )
        return await loop.run_in_executor(self._executor, fn, *args)

    def _require_initialized(self, function: str) -> None:
        if not self.initialized:
            raise MLAPIStatusError(
                -4, function=function,
                message=self._init_error or "SDK not initialized",
            )

    def _resolve_area(self, type_: str, index: int, function: str) -> tuple[list[int], _AreaState]:
        key = (type_, index)
        if key not in self._area_value:
            raise MLAPIStatusError(
                -102, function=function,
                message=f"Unknown area ({type_}, {index})",
            )
        return self._area_value[key], self._state[key]

    async def _apply(self, area_bytes: list[int], st: _AreaState, function: str) -> None:
        mode_int = LIGHTING_MODES.get(st.mode)
        if mode_int is None:
            raise MLAPIStatusError(
                -103, function=function,
                message=f"Unsupported style: {st.mode!r}. "
                        f"Supported: {SUPPORTED_STYLES}",
            )
        try:
            await self._call(
                self._backend.set_area, area_bytes,
                mode=mode_int,
                r=st.r, g=st.g, b=st.b,
                brightness=st.brightness,
                speed=st.speed,
                color_selection=st.color_selection,
            )
        except Exception as e:
            raise MLAPIStatusError(-1, function=function, message=str(e)) from e

    # ---------------- public setters ----------------

    async def set_color(self, type_: str, index: int, r: int, g: int, b: int) -> None:
        logger.info("set_color %s[%d] rgb=(%d,%d,%d)", type_, index, r, g, b)
        self._require_initialized("set_color")
        area_bytes, st = self._resolve_area(type_, index, "set_color")
        async with self._lock:
            # Setting a colour implies switching back to a static style so the
            # colour is actually visible (animated modes ignore the static RGB).
            st.mode = "NoAnimation"
            st.r, st.g, st.b = r, g, b
            await self._apply(area_bytes, st, "set_color")
            logger.info("set_color %s[%d] done", type_, index)

    async def set_style(self, type_: str, index: int, style: str) -> None:
        logger.info("set_style %s[%d] -> %r", type_, index, style)
        self._require_initialized("set_style")
        area_bytes, st = self._resolve_area(type_, index, "set_style")
        if style not in LIGHTING_MODES:
            raise MLAPIStatusError(
                -103, function="set_style",
                message=f"Unsupported style: {style!r}. "
                        f"Supported: {SUPPORTED_STYLES}",
            )
        async with self._lock:
            st.mode = style
            await self._apply(area_bytes, st, "set_style")
            logger.info("set_style %s[%d] done", type_, index)

    async def set_brightness(self, type_: str, index: int, level: int) -> None:
        logger.info("set_brightness %s[%d] level=%d", type_, index, level)
        self._require_initialized("set_brightness")
        area_bytes, st = self._resolve_area(type_, index, "set_brightness")
        if not 0 <= level <= BRIGHTNESS_MAX:
            raise MLAPIStatusError(
                -101, function="set_brightness",
                message=f"brightness {level} out of range 0..{BRIGHTNESS_MAX}",
            )
        async with self._lock:
            st.brightness = level
            await self._apply(area_bytes, st, "set_brightness")
            logger.info("set_brightness %s[%d] done", type_, index)

    async def set_speed(self, type_: str, index: int, level: int) -> None:
        logger.info("set_speed %s[%d] level=%d", type_, index, level)
        self._require_initialized("set_speed")
        area_bytes, st = self._resolve_area(type_, index, "set_speed")
        if not 0 <= level <= SPEED_MAX:
            raise MLAPIStatusError(
                -101, function="set_speed",
                message=f"speed {level} out of range 0..{SPEED_MAX}",
            )
        async with self._lock:
            st.speed = level
            await self._apply(area_bytes, st, "set_speed")
            logger.info("set_speed %s[%d] done", type_, index)

    async def set_per_led_frame(
        self, type_: str, index: int, colors: list[tuple[int, int, int]],
    ) -> None:
        # Per-LED control needs Gen2-API on a different class — Phase 3.
        raise MLAPIStatusError(
            -103, function="set_per_led_frame",
            message="per-LED frames not yet supported on this backend",
        )

    async def get_state(self, type_: str, index: int) -> LedAreaState:
        self._require_initialized("get_state")
        _, st = self._resolve_area(type_, index, "get_state")
        return st.as_state(type_, index)

    # ---------------- recovery ----------------

    async def recover(self) -> bool:
        """Re-bind to the hardware (e.g. after MSI Center opened/closed)."""
        if self._recovery_in_progress:
            return False
        self._recovery_in_progress = True
        self._recovery_attempts += 1
        try:
            logger.warning("=== recovery #%d: re-binding hardware ===",
                            self._recovery_attempts)
            async with self._lock:
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(self._executor, self._backend.release)
                self._init_error = None
                self._areas.clear()
                self._area_index.clear()
                self._area_value.clear()
                self._state.clear()
            await self.initialize()
            return self.initialized
        finally:
            self._recovery_in_progress = False
