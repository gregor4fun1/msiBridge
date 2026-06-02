"""In-memory fake of the MSI Mystic Light DLL.

Designed to be drop-in compatible with ``ctypes.CDLL`` for the subset of
calls our controller makes. SAFEARRAYs returned to the caller are real
SAFEARRAY pointers allocated via OleAut32 so the marshalling code paths
exercised in tests match production.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from comtypes import BSTR

from msi_bridge.sdk.safearray import list_to_bstr_safearray

# Status codes (subset)
MLAPI_OK = 0
MLAPI_DEVICE_NOT_FOUND = -102
MLAPI_NOT_SUPPORTED = -103
MLAPI_INVALID_ARGUMENT = -101


@dataclass
class AreaSpec:
    type: str
    led_count: int
    areas: list[dict[str, Any]]  # per area: name, styles, leds, max_bright, max_speed
    device_name: str = "Device"


def _bstr_str(arg: Any) -> str:
    """Accept either a BSTR or a raw str (helpful for assertions)."""
    if isinstance(arg, BSTR):
        return arg.value or ""
    if isinstance(arg, str):
        return arg
    if hasattr(arg, "value"):
        return arg.value or ""
    return str(arg)


def _to_int(arg: Any) -> int:
    """Accept either a plain int or a ctypes integer (c_uint32 etc.).

    In Python 3.14 int(c_uint32(x)) raises ValueError because ctypes no
    longer delegates __int__ to the raw bytes; use .value instead.
    """
    if isinstance(arg, int):
        return arg
    if hasattr(arg, "value"):
        return int(arg.value)
    return int(arg)


class FakeMlapiDll:
    """Fake DLL behaving like the MSI Mystic Light SDK.

    Methods are named exactly like the DLL exports (``MLAPI_*``). Each call is
    appended to ``self.calls`` as a tuple beginning with the function name.

    Use ``register_delay(name, seconds)`` to insert artificial slowdowns for
    backpressure tests.
    """

    def __init__(self, devices: list[AreaSpec]) -> None:
        self._devices = devices
        self._initialized = False
        self._lock = threading.Lock()
        self.calls: list[tuple] = []
        self.current_style: dict[tuple[str, int], str] = {}
        self.current_color: dict[tuple[str, int], tuple[int, int, int]] = {}
        self.current_bright: dict[tuple[str, int], int] = {}
        self.current_speed: dict[tuple[str, int], int] = {}
        self.notify_callback: Callable[[], None] | None = None
        self._delays: dict[str, float] = {}
        self._error_overrides: dict[str, int] = {}
        # SAFEARRAY pointers we have allocated and are not yet freed.
        self._allocated: list = []

    # --- Test-only knobs ----------------------------------------------------

    def register_delay(self, function: str, seconds: float) -> None:
        self._delays[function] = seconds

    def force_error(self, function: str, code: int) -> None:
        self._error_overrides[function] = code

    def fire_control_notify(self) -> None:
        """Invoke the registered callback as the SDK would (from a thread)."""
        if self.notify_callback is None:
            return
        t = threading.Thread(target=self.notify_callback, daemon=True)
        t.start()
        t.join()

    def _record(self, *parts) -> None:
        with self._lock:
            self.calls.append(parts)

    def _maybe_delay(self, fn: str) -> None:
        d = self._delays.get(fn)
        if d:
            time.sleep(d)

    def _maybe_override(self, fn: str) -> int | None:
        return self._error_overrides.get(fn)

    def _area(self, type_: str, index: int) -> dict | None:
        for d in self._devices:
            if d.type == type_:
                if 0 <= index < len(d.areas):
                    return d.areas[index]
                return None
        return None

    def _device(self, type_: str) -> AreaSpec | None:
        for d in self._devices:
            if d.type == type_:
                return d
        return None

    # --- MLAPI surface ------------------------------------------------------

    def MLAPI_Initialize(self) -> int:
        self._record("MLAPI_Initialize")
        self._maybe_delay("MLAPI_Initialize")
        if (r := self._maybe_override("MLAPI_Initialize")) is not None:
            return r
        self._initialized = True
        return MLAPI_OK

    def MLAPI_Release(self) -> int:
        self._record("MLAPI_Release")
        self._initialized = False
        return MLAPI_OK

    def MLAPI_GetErrorMessage(self, code, out_bstr) -> int:
        msg = f"Fake error {int(code) if hasattr(code, '__int__') else code}"
        out_bstr.contents.value = msg
        return MLAPI_OK

    def MLAPI_GetDeviceInfo(self, p_types, p_counts) -> int:
        self._record("MLAPI_GetDeviceInfo")
        self._maybe_delay("MLAPI_GetDeviceInfo")
        types = [d.type for d in self._devices]
        counts = [str(d.led_count) for d in self._devices]
        sa_types = list_to_bstr_safearray(types)
        sa_counts = list_to_bstr_safearray(counts)
        self._allocated.extend([sa_types, sa_counts])
        p_types.contents.value = sa_types.value
        p_counts.contents.value = sa_counts.value
        return MLAPI_OK

    def MLAPI_GetDeviceName(self, type_, p_arr) -> int:
        self._record("MLAPI_GetDeviceName", _bstr_str(type_))
        d = self._device(_bstr_str(type_))
        if d is None:
            return MLAPI_DEVICE_NOT_FOUND
        sa = list_to_bstr_safearray([d.device_name])
        self._allocated.append(sa)
        p_arr.contents.value = sa.value
        return MLAPI_OK

    def MLAPI_GetDeviceNameEx(self, type_, index, out_bstr) -> int:
        self._record("MLAPI_GetDeviceNameEx", _bstr_str(type_), _to_int(index))
        d = self._device(_bstr_str(type_))
        if d is None:
            return MLAPI_DEVICE_NOT_FOUND
        out_bstr.contents.value = d.device_name
        return MLAPI_OK

    def MLAPI_GetLedInfo(self, type_, index, p_name, p_styles) -> int:
        self._record("MLAPI_GetLedInfo", _bstr_str(type_), _to_int(index))
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        p_name.contents.value = a["name"]
        sa = list_to_bstr_safearray(list(a["styles"]))
        self._allocated.append(sa)
        p_styles.contents.value = sa.value
        return MLAPI_OK

    def MLAPI_GetLedName(self, type_, p_arr) -> int:
        self._record("MLAPI_GetLedName", _bstr_str(type_))
        d = self._device(_bstr_str(type_))
        if d is None:
            return MLAPI_DEVICE_NOT_FOUND
        names: list[str] = []
        for idx, area in enumerate(d.areas):
            for led in area["leds"]:
                names.append(f"{idx}:{led}")
        sa = list_to_bstr_safearray(names)
        self._allocated.append(sa)
        p_arr.contents.value = sa.value
        return MLAPI_OK

    def MLAPI_GetLedColor(self, type_, index, pr, pg, pb) -> int:
        self._record("MLAPI_GetLedColor", _bstr_str(type_), _to_int(index))
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        r, g, b = self.current_color.get((_bstr_str(type_), _to_int(index)), (0, 0, 0))
        pr.contents.value = r
        pg.contents.value = g
        pb.contents.value = b
        return MLAPI_OK

    def MLAPI_GetLedStyle(self, type_, index, p_style) -> int:
        self._record("MLAPI_GetLedStyle", _bstr_str(type_), _to_int(index))
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        s = self.current_style.get((_bstr_str(type_), _to_int(index)), a["styles"][0])
        p_style.contents.value = s
        return MLAPI_OK

    def MLAPI_GetLedMaxBright(self, type_, index, p_lvl) -> int:
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        if a["max_bright"] == 0:
            return MLAPI_NOT_SUPPORTED
        p_lvl.contents.value = a["max_bright"]
        return MLAPI_OK

    def MLAPI_GetLedBright(self, type_, index, p_lvl) -> int:
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None or a["max_bright"] == 0:
            return MLAPI_NOT_SUPPORTED if a else MLAPI_DEVICE_NOT_FOUND
        p_lvl.contents.value = self.current_bright.get((_bstr_str(type_), _to_int(index)), 0)
        return MLAPI_OK

    def MLAPI_GetLedMaxSpeed(self, type_, index, p_lvl) -> int:
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        if a["max_speed"] == 0:
            return MLAPI_NOT_SUPPORTED
        p_lvl.contents.value = a["max_speed"]
        return MLAPI_OK

    def MLAPI_GetLedSpeed(self, type_, index, p_lvl) -> int:
        a = self._area(_bstr_str(type_), _to_int(index))
        if a is None or a["max_speed"] == 0:
            return MLAPI_NOT_SUPPORTED if a else MLAPI_DEVICE_NOT_FOUND
        p_lvl.contents.value = self.current_speed.get((_bstr_str(type_), _to_int(index)), 0)
        return MLAPI_OK

    def MLAPI_SetLedColor(self, type_, index, r, g, b) -> int:
        type_s = _bstr_str(type_)
        idx = _to_int(index)
        self._record("MLAPI_SetLedColor", type_s, idx, _to_int(r), _to_int(g), _to_int(b))
        self._maybe_delay("MLAPI_SetLedColor")
        if (rc := self._maybe_override("MLAPI_SetLedColor")) is not None:
            return rc
        a = self._area(type_s, idx)
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        # Silently no-op if not in a static style (matches real SDK gotcha)
        style = self.current_style.get((type_s, idx))
        if style not in {"No animation", "Static", "NoAnimation"}:
            return MLAPI_OK
        self.current_color[(type_s, idx)] = (_to_int(r), _to_int(g), _to_int(b))
        return MLAPI_OK

    def MLAPI_SetLedColors(self, type_, index, p_names, p_r, p_g, p_b) -> int:
        self._record("MLAPI_SetLedColors", _bstr_str(type_), _to_int(index))
        return MLAPI_OK

    def MLAPI_SetLedColorsSync(self, type_, p_names, p_r, p_g, p_b) -> int:
        type_s = _bstr_str(type_)
        self._record("MLAPI_SetLedColorsSync", type_s)
        self._maybe_delay("MLAPI_SetLedColorsSync")
        if (rc := self._maybe_override("MLAPI_SetLedColorsSync")) is not None:
            return rc
        d = self._device(type_s)
        if d is None:
            return MLAPI_DEVICE_NOT_FOUND
        return MLAPI_OK

    def MLAPI_SetLedColorEx(self, *args) -> int:
        self._record("MLAPI_SetLedColorEx", *(_bstr_str(a) if isinstance(a, BSTR) else _to_int(a) for a in args))
        return MLAPI_OK

    def MLAPI_SetLedColorSync(self, *args) -> int:
        self._record("MLAPI_SetLedColorSync", *(_bstr_str(a) if isinstance(a, BSTR) else _to_int(a) for a in args))
        return MLAPI_OK

    def MLAPI_SetLedStyle(self, type_, index, style) -> int:
        type_s = _bstr_str(type_)
        idx = _to_int(index)
        style_s = _bstr_str(style)
        self._record("MLAPI_SetLedStyle", type_s, idx, style_s)
        a = self._area(type_s, idx)
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        if style_s not in a["styles"]:
            return MLAPI_NOT_SUPPORTED
        self.current_style[(type_s, idx)] = style_s
        return MLAPI_OK

    def MLAPI_SetLedBright(self, type_, index, level) -> int:
        type_s = _bstr_str(type_)
        idx = _to_int(index)
        lvl = _to_int(level)
        self._record("MLAPI_SetLedBright", type_s, idx, lvl)
        a = self._area(type_s, idx)
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        if a["max_bright"] == 0:
            return MLAPI_NOT_SUPPORTED
        if lvl > a["max_bright"]:
            return MLAPI_INVALID_ARGUMENT
        self.current_bright[(type_s, idx)] = lvl
        return MLAPI_OK

    def MLAPI_SetLedSpeed(self, type_, index, level) -> int:
        type_s = _bstr_str(type_)
        idx = _to_int(index)
        lvl = _to_int(level)
        self._record("MLAPI_SetLedSpeed", type_s, idx, lvl)
        a = self._area(type_s, idx)
        if a is None:
            return MLAPI_DEVICE_NOT_FOUND
        if a["max_speed"] == 0:
            return MLAPI_NOT_SUPPORTED
        if lvl > a["max_speed"]:
            return MLAPI_INVALID_ARGUMENT
        self.current_speed[(type_s, idx)] = lvl
        return MLAPI_OK

    def MLAPI_MysticLightControlNotify(self, callback) -> int:
        self.notify_callback = callback
        return MLAPI_OK
