"""RegistryBackend-shaped fake for controller/API tests. Records calls and
keeps an in-memory live state so /devices and /mystic-light/state read back."""
from __future__ import annotations

from msi_bridge.mystic_light.sdk import subparams
from msi_bridge.mystic_light.sdk.registry_backend import AreaWrite, LiveArea
from msi_bridge.mystic_light.sdk.support_db import PerAreaSpec, ui_name

# Rig style lists (control-critical IDs; see the format doc).
_MB_IDS = (0x13, 0x43, 0x2C, 0x44, 0x41, 0x1B, 0x1C, 0x15, 0x45, 0x46,
           0xA5, 0xA6, 0xA7, 0x93, 0x94, 0x95, 0x96, 0xC1, 0xC2, 0xC3,
           0xC4, 0xC8, 0x22, 0x2E)
_GPU_IDS = (0x13, 0x42, 0x61, 0x70, 0x63, 0x64, 0x45, 0x62, 0x60, 0x1B,
            0x1C, 0x1E, 0x15)
_RAM_IDS = (0x13, 0x15, 0x1B, 0x71, 0x43, 0x77, 0x42, 0xC8)


def _spec(type_, index, device_class, match_key, name, device_name, ids,
          max_bright, max_speed):
    return PerAreaSpec(
        device_class=device_class, match_key=match_key, display_name=name,
        supported_mode_ids=ids, supported_modes=tuple(ui_name(i) for i in ids),
        default_rgb=(255, 0, 0), max_speed=max_speed, speed_default=2,
        max_bright=max_bright, brightness_default=max_bright,
        type=type_, index=index, device_name=device_name,
    )


def rig_specs() -> list[PerAreaSpec]:
    mb_names = ["PCH", "Audio Line", "JRGB1", "JARGB_V2_1", "JARGB_V2_2"]
    specs = [
        _spec("MSI_MB", i, "M01", n, n, "MSI MS-7D93", _MB_IDS, 5, 3)
        for i, n in enumerate(mb_names)
    ]
    specs.append(_spec("MSI_VGA", 0, "V01", "10DE278251321462",
                       "NVIDIA GeForce RTX 4070 Ti", "NVIDIA GeForce RTX 4070 Ti",
                       _GPU_IDS, 5, 3))
    specs.append(_spec("MSI_DRAM", 0, "T01", "CORSAIR VENGEANCE RGB PRO",
                       "CORSAIR VENGEANCE RGB PRO", "CORSAIR VENGEANCE RGB PRO",
                       _RAM_IDS, 0, 3))
    return specs


class FakeBackend:
    def __init__(self) -> None:
        self._initialized = False
        self._degraded = False
        self._init_error: str | None = None
        self._areas: list[PerAreaSpec] = []
        self._live: dict[tuple[str, int], LiveArea] = {}
        self._reg: dict[str, str] = {}
        self.calls: list[tuple] = []
        self._init_should_degrade = False
        self._apply_error: BaseException | None = None

    # ---- properties ----
    @property
    def initialized(self) -> bool:
        return self._initialized and not self._degraded

    @property
    def degraded(self) -> bool:
        return self._degraded

    @property
    def init_error(self) -> str | None:
        return self._init_error

    @property
    def discovered_areas(self) -> list[PerAreaSpec]:
        return list(self._areas)

    # ---- test knobs ----
    def force_degraded(self, reason: str = "fake degraded") -> None:
        self._init_should_degrade = True
        self._degrade_reason = reason

    def force_apply_error(self, exc: BaseException) -> None:
        self._apply_error = exc

    # ---- lifecycle ----
    def initialize(self) -> None:
        self.calls.append(("initialize",))
        if self._init_should_degrade:
            self._degraded = True
            self._init_error = getattr(self, "_degrade_reason", "degraded")
            return
        self._areas = rig_specs()
        for s in self._areas:
            idx = s.static_mode_index or 0
            self._live[s.key] = LiveArea(
                type=s.type, index=s.index, mode_index=idx,
                r=255, g=255, b=255, rgb_mode="F", speed=2,
                brightness=s.brightness_default,
            )
        self._initialized = True

    def release(self) -> None:
        self.calls.append(("release",))
        self._initialized = False

    # ---- writes ----
    def set_area(self, spec, *, mode_index=None, r=None, g=None, b=None,
                 brightness=None, speed=None) -> None:
        self.calls.append(("set_area", spec.key, mode_index, r, g, b,
                           brightness, speed))
        self._patch(spec.key, mode_index, r, g, b, brightness, speed)

    def apply_bulk(self, writes: list[AreaWrite], extra=None) -> None:
        self.calls.append(("apply_bulk", tuple(w.spec.key for w in writes),
                           dict(extra or {})))
        if self._apply_error is not None:
            raise self._apply_error
        self._reg.update(extra or {})
        for w in writes:
            self._patch(w.spec.key, w.mode_index, w.r, w.g, w.b,
                        w.brightness, w.speed)

    def _patch(self, key, mode_index, r, g, b, brightness, speed) -> None:
        la = self._live[key]
        if mode_index is not None:
            la.mode_index = mode_index
        if r is not None:
            la.r, la.g, la.b = r, g, b
        if brightness is not None:
            la.brightness = brightness
        if speed is not None:
            la.speed = speed

    def live_state_snapshot(self) -> list[LiveArea]:
        return [self._live[s.key] for s in self._areas]

    def read_param_state(self, specs) -> dict:
        return {s.key: subparams.decode_params(s, self._reg.get) for s in specs}

    # ---- All-Sync ----
    def set_allsync(self, device_ids, mode, params) -> None:
        self.calls.append(("set_allsync", tuple(device_ids), mode, params))
        self._allsync = {"devices": list(device_ids), "mode": mode, "params": params}

    def leave_allsync(self, device_id) -> None:
        self.calls.append(("leave_allsync", device_id))

    def disable_allsync(self) -> None:
        self.calls.append(("disable_allsync",))
        self._allsync = {"devices": [], "mode": None, "params": None}

    def read_allsync(self) -> dict:
        return getattr(self, "_allsync", {"devices": [], "mode": None, "params": None})
