"""Rig-scoped, value-based mode sub-parameters (Phase 3b).

A descriptor per param *kind* (direction, cycle_number, palette, cpu_temp,
disable_zones), each with validate/encode/decode. `descriptors_for(spec,
style_id)` gates which params a given (area, mode) accepts. Encodings are
verified in docs/superpowers/notes/2026-06-06-rig-subparams.md.
"""
from __future__ import annotations

from typing import Any, Callable, Protocol

from msi_bridge.mystic_light.sdk.support_db import PerAreaSpec

# EnumStyle ids that gate sub-params (see the notes).
OFF = 0x13
STATIC = 0x15
FLAME = 0x2C
CPUTEMP = 0x46
GPU_WAVE = 0x42
GPU_COLORCYCLE = 0x70
RAM_RAINBOW = 0x43

Reader = Callable[[str], "str | None"]


class ParamError(ValueError):
    """An invalid, out-of-range, or not-accepted sub-parameter value."""


class ParamDescriptor(Protocol):
    name: str
    kind: str
    def shape(self) -> dict: ...
    def validate(self, value: Any) -> None: ...
    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]: ...
    def decode(self, read: Reader, spec: PerAreaSpec) -> Any: ...


def _rgb_ok(c: Any) -> bool:
    return (isinstance(c, (list, tuple)) and len(c) == 3
            and all(isinstance(x, int) and 0 <= x <= 255 for x in c))


class DirectionParam:
    name = "direction"
    kind = "int"

    @staticmethod
    def _reg_off(spec: PerAreaSpec) -> tuple[str, int]:
        if spec.device_class.startswith("V"):
            return ("VGA DIRECTION", 0)
        return ("CORSAIR DRAM DIRECTION", 2)

    def shape(self) -> dict:
        return {"name": self.name, "kind": self.kind, "min": 0, "max": 1,
                "default": 0}

    def validate(self, value: Any) -> None:
        if not isinstance(value, int) or value not in (0, 1):
            raise ParamError("direction must be 0 or 1")

    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]:
        reg, off = self._reg_off(spec)
        return {reg: str(value + off)}

    def decode(self, read: Reader, spec: PerAreaSpec) -> Any:
        reg, off = self._reg_off(spec)
        raw = read(reg)
        try:
            return None if raw is None else int(raw) - off
        except ValueError:
            return None


class CycleNumberParam:
    name = "cycle_number"
    kind = "int"

    @staticmethod
    def _jrainbow_n(spec: PerAreaSpec) -> int:
        # "JARGB_V2_1" -> 1, "JARGB_V2_2" -> 2
        return int(spec.display_name.rsplit("_", 1)[-1])

    def shape(self) -> dict:
        return {"name": self.name, "kind": self.kind, "min": 1, "max": 255,
                "default": 100}

    def validate(self, value: Any) -> None:
        if not isinstance(value, int) or not 1 <= value <= 255:
            raise ParamError("cycle_number must be an int in 1..255")

    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]:
        n = self._jrainbow_n(spec)
        return {f"JRAINBOW{n}_CycleNumber": str(value), "CycleNumber": f"*{value}"}

    def decode(self, read: Reader, spec: PerAreaSpec) -> Any:
        raw = read(f"JRAINBOW{self._jrainbow_n(spec)}_CycleNumber")
        try:
            return None if raw in (None, "") else int(raw)
        except ValueError:
            return None


class PaletteParam:
    name = "palette"
    kind = "rgb_list"

    @staticmethod
    def _regs(spec: PerAreaSpec) -> list[str]:
        if spec.device_class.startswith("V"):
            return ["MultiColors0"]
        return ["MultiColorsM", "MultiColorsM_Flame"]

    def shape(self) -> dict:
        # MSI factory default: all 12 slots red (MainWindow.cs:2809/:31825).
        return {"name": self.name, "kind": self.kind, "max_colors": 12,
                "default": [[255, 0, 0] for _ in range(12)]}

    def validate(self, value: Any) -> None:
        if not isinstance(value, list) or not 1 <= len(value) <= 12:
            raise ParamError("palette must be a list of 1..12 [r,g,b]")
        if not all(_rgb_ok(c) for c in value):
            raise ParamError("each palette colour must be [r,g,b] in 0..255")

    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]:
        slots = list(value) + [[0, 0, 0]] * (12 - len(value))
        csv = ",".join(str(x) for c in slots for x in c)
        return {reg: csv for reg in self._regs(spec)}

    def decode(self, read: Reader, spec: PerAreaSpec) -> Any:
        raw = read(self._regs(spec)[0])
        if not raw:
            return None
        nums = [int(x) for x in raw.split(",") if x != ""]
        return [nums[i:i + 3] for i in range(0, len(nums) - len(nums) % 3, 3)]


class CpuTempParam:
    name = "cpu_temp"
    kind = "cpu_temp"

    def shape(self) -> dict:
        return {"name": self.name, "kind": self.kind,
                "colors": 3, "thresholds": 3, "max_threshold": 127,
                # MSI factory default: green/blue/red bands, 50/70/90 °C
                # (MainWindow.cs:2835-2837 colours, :241-245 thresholds).
                "default": {"colors": [[0, 255, 0], [0, 0, 255], [255, 0, 0]],
                            "thresholds": [50, 70, 90]}}

    def validate(self, value: Any) -> None:
        if not isinstance(value, dict):
            raise ParamError("cpu_temp must be an object")
        colors = value.get("colors")
        thr = value.get("thresholds")
        if not isinstance(colors, list) or len(colors) != 3 or not all(_rgb_ok(c) for c in colors):
            raise ParamError("cpu_temp.colors must be exactly 3 [r,g,b] in 0..255")
        if (not isinstance(thr, list) or len(thr) != 3
                or not all(isinstance(t, int) and 0 <= t <= 127 for t in thr)):
            raise ParamError("cpu_temp.thresholds must be exactly 3 ints in 0..127")

    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]:
        colors = value["colors"]
        thr = value["thresholds"]
        csv = ",".join(str(x) for c in colors for x in c)
        out = {"MultiColorsMB_CPUTemp": csv}
        for i, t in enumerate(thr):
            out[f"MB_CPUTemp{i}"] = str(t)
        return out

    def decode(self, read: Reader, spec: PerAreaSpec) -> Any:
        raw = read("MultiColorsMB_CPUTemp")
        thr = [read(f"MB_CPUTemp{i}") for i in range(3)]
        if not raw or any(t is None for t in thr):
            return None
        nums = [int(x) for x in raw.split(",") if x != ""][:9]
        colors = [nums[i:i + 3] for i in range(0, 9, 3)]
        return {"colors": colors, "thresholds": [int(t) for t in thr]}


class DisableZonesParam:
    name = "disable_zones"
    kind = "zones"

    def shape(self) -> dict:
        # MSI factory default: all zones active (1,1,1) — a checked box is an
        # active/lit zone (MainWindow.cs:32328-32332). True == zone on.
        return {"name": self.name, "kind": self.kind, "fields": ["front", "side"],
                "default": {"front": True, "side": True}}

    def validate(self, value: Any) -> None:
        if (not isinstance(value, dict)
                or not all(k in ("front", "side") for k in value)
                or not all(isinstance(v, bool) for v in value.values())):
            raise ParamError("disable_zones must be {front?: bool, side?: bool}")

    def encode(self, value: Any, spec: PerAreaSpec) -> dict[str, str]:
        side = 1 if value.get("side") else 0
        front = 1 if value.get("front") else 0
        return {"0VGA_DISABLE_COMMAND": f"{side},{front},0"}

    def decode(self, read: Reader, spec: PerAreaSpec) -> Any:
        raw = read("0VGA_DISABLE_COMMAND")
        if not raw:
            return None
        parts = raw.split(",")
        if len(parts) < 2:
            return None
        return {"side": parts[0] == "1", "front": parts[1] == "1"}


DIRECTION = DirectionParam()
CYCLE_NUMBER = CycleNumberParam()
PALETTE = PaletteParam()
CPU_TEMP = CpuTempParam()
DISABLE_ZONES = DisableZonesParam()


def descriptors_for(spec: PerAreaSpec, style_id: int) -> dict[str, ParamDescriptor]:
    """The sub-params a given (area, mode) accepts. Gating per the notes."""
    out: dict[str, ParamDescriptor] = {}
    dc = spec.device_class[0]
    if dc == "M":
        if style_id == FLAME:
            out["palette"] = PALETTE
        if style_id == CPUTEMP:
            out["cpu_temp"] = CPU_TEMP
        if spec.display_name.startswith("JARGB_V2") and style_id not in (OFF, STATIC):
            out["cycle_number"] = CYCLE_NUMBER
    elif dc == "V":
        if style_id == GPU_WAVE:
            out["direction"] = DIRECTION
        if style_id == GPU_COLORCYCLE:
            out["palette"] = PALETTE
        out["disable_zones"] = DISABLE_ZONES        # written every GPU apply
    elif dc == "T":
        if style_id == RAM_RAINBOW:
            out["direction"] = DIRECTION
    return out


def all_descriptors_for_area(spec: PerAreaSpec) -> dict[str, ParamDescriptor]:
    out: dict[str, ParamDescriptor] = {}
    for sid in spec.supported_mode_ids:
        out.update(descriptors_for(spec, sid))
    return out


def encode_params(spec: PerAreaSpec, style_id: int,
                  params: dict[str, Any]) -> dict[str, str]:
    """Validate `params` against the mode's descriptors and return the registry
    writes. Raises ParamError on an unknown/unaccepted/invalid param."""
    avail = descriptors_for(spec, style_id)
    out: dict[str, str] = {}
    for name, value in params.items():
        desc = avail.get(name)
        if desc is None:
            raise ParamError(
                f"param {name!r} not accepted by this mode "
                f"(accepted: {sorted(avail)})")
        desc.validate(value)
        out.update(desc.encode(value, spec))
    return out


def decode_params(spec: PerAreaSpec, read: Reader) -> dict[str, Any]:
    """Current decoded values of every param the area can take (None if unset)."""
    return {name: desc.decode(read, spec)
            for name, desc in all_descriptors_for_area(spec).items()}


def params_by_mode(spec: PerAreaSpec) -> dict[str, list[dict]]:
    """For /devices discovery: mode-name -> accepted param shapes (modes with
    no params are omitted)."""
    out: dict[str, list[dict]] = {}
    for i, sid in enumerate(spec.supported_mode_ids):
        descs = descriptors_for(spec, sid)
        if descs:
            out[spec.supported_modes[i]] = [d.shape() for d in descs.values()]
    return out
