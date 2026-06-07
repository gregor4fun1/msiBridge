"""RegistryBackend — drives MSI LEDs via MSI Center's SettingData registry
path (write SettingData + ML_UI_Apply=True; LEDKeeper2 applies to hardware).

Coexists with MSI Center; no kernel driver. See
docs/superpowers/notes/2026-06-05-msi-center-settingdata-format.md.
"""
from __future__ import annotations

import dataclasses
import logging
import os
import subprocess
import time
import winreg
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from msi_bridge.errors import (
    MLAPI_DEVICE_NOT_FOUND,
    MLAPI_NOT_INITIALIZED,
    MLAPI_NOT_SUPPORTED,
    MLAPI_TIMEOUT,
    MLAPIStatusError,
)
from msi_bridge.sdk import settingdata, subparams
from msi_bridge.sdk.support_db import PerAreaSpec, SupportDb

logger = logging.getLogger("msi_bridge.registry_backend")

REG_PATH = r"SOFTWARE\WOW6432Node\MSI\MSI Center\Component\Mystic Light\LED"
REG_ROOT = winreg.HKEY_LOCAL_MACHINE
TYPE_FOR_CLASS = {"M": "MSI_MB", "V": "MSI_VGA", "T": "MSI_DRAM"}
DEFAULT_BACKOFF = (1, 2, 4, 8, 16, 30, 30, 30)


def _is_elevated() -> bool | None:
    """True/False if the process is elevated on Windows; None if undeterminable
    (non-Windows or the check failed)."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return None


@dataclass
class LiveArea:
    type: str
    index: int
    mode_index: int
    r: int
    g: int
    b: int
    rgb_mode: str
    speed: int
    brightness: int


@dataclass
class AreaWrite:
    spec: PerAreaSpec
    mode_index: int | None = None
    r: int | None = None
    g: int | None = None
    b: int | None = None
    brightness: int | None = None
    speed: int | None = None


class RegistryEnvironment(Protocol):
    def read_value(self, name: str) -> str | None: ...
    def set_value(self, name: str, value: str) -> None: ...
    def services_ready(self) -> bool: ...


class WinRegEnvironment:
    """Real winreg + MSI service/process readiness checks."""

    def read_value(self, name: str) -> str | None:
        try:
            with winreg.OpenKey(REG_ROOT, REG_PATH, 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
                value, _ = winreg.QueryValueEx(k, name)
                return str(value)
        except FileNotFoundError:
            return None

    def set_value(self, name: str, value: str) -> None:
        with winreg.OpenKey(REG_ROOT, REG_PATH, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE | winreg.KEY_WOW64_64KEY) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, value)

    def services_ready(self) -> bool:
        if not (self._service_running("MSI_Center_Service")
                and self._service_running("Mystic_Light_Service")
                and self._process_alive("LEDKeeper2.exe")):
            return False
        try:
            with winreg.OpenKey(REG_ROOT, REG_PATH, 0,
                                winreg.KEY_READ | winreg.KEY_WOW64_64KEY):
                return True
        except OSError:
            return False

    @staticmethod
    def _service_running(name: str) -> bool:
        try:
            out = subprocess.run(["sc", "query", name], capture_output=True,
                                 text=True, timeout=5).stdout
            return "RUNNING" in out
        except Exception:
            return False

    @staticmethod
    def _process_alive(image: str) -> bool:
        try:
            out = subprocess.run(["tasklist", "/FI", f"IMAGENAME eq {image}"],
                                 capture_output=True, text=True, timeout=5).stdout
            return image.lower() in out.lower()
        except Exception:
            return False


class RegistryBackend:
    def __init__(self, *, env: RegistryEnvironment | None = None,
                 support_db: SupportDb | None = None,
                 dat_path: Path | None = None,
                 wait_timeout_s: float = 120.0,
                 backoff=DEFAULT_BACKOFF, sleep=time.sleep,
                 ack_timeout_s: float = 5.0, reassert_every: int = 25) -> None:
        self._env = env or WinRegEnvironment()
        self._db = support_db
        self._dat_path = dat_path
        self._wait_timeout_s = wait_timeout_s
        self._backoff = tuple(backoff)
        self._sleep = sleep
        self._ack_timeout_s = ack_timeout_s
        # Re-assert ML_UI_Apply every Nth poll (~0.5s at the 0.02s poll
        # interval) so a trigger missed during an MSI Center sync window is
        # re-fired once LEDKeeper2 is free. 0 disables re-assertion.
        self._reassert_every = reassert_every
        self._areas: list[PerAreaSpec] = []
        self._initialized = False
        self._degraded = False
        self._init_error: str | None = None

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

    # ---- lifecycle ----
    def initialize(self) -> None:
        if not self._wait_ready():
            self._degraded = True
            self._init_error = "MSI Center services not ready after wait timeout"
            logger.warning(self._init_error)
            return
        try:
            if self._db is None:
                self._db = SupportDb.load(self._dat_path)
            blob = self._env.read_value("SettingData")
            if not blob:
                raise RuntimeError("SettingData registry value is empty/missing")
            entries = settingdata.parse(blob)
            self._areas = self._build_specs(entries)
            self._initialized = True
            self._degraded = False
            self._init_error = None
            logger.info("RegistryBackend initialised: %d areas", len(self._areas))
            if _is_elevated() is False:
                logger.warning(
                    "Bridge is NOT running with administrator privileges; "
                    "registry writes (LED applies) will be denied. Start it "
                    "elevated or via tools/install-autostart.ps1.")
        except Exception as e:  # noqa: BLE001 - degrade, never crash
            self._degraded = True
            self._init_error = f"{type(e).__name__}: {e}"
            logger.exception("RegistryBackend init failed")

    def release(self) -> None:
        self._initialized = False
        self._areas = []

    # ---- internals ----
    def _wait_ready(self) -> bool:
        if self._env.services_ready():
            return True
        start = time.monotonic()
        delays = self._backoff or (1,)
        i = 0
        while time.monotonic() - start < self._wait_timeout_s:
            delay = delays[min(i, len(delays) - 1)]
            logger.info("waiting for MSI Center services (sleep %ss)", delay)
            self._sleep(delay)
            if self._env.services_ready():
                return True
            i += 1
        return self._env.services_ready()

    def _build_specs(self, entries: list[settingdata.DeviceEntry]) -> list[PerAreaSpec]:
        counters: dict[str, int] = {}
        specs: list[PerAreaSpec] = []
        for entry in entries:
            spec = self._spec_for_entry(entry)
            if spec is None:
                continue
            bridge_type = TYPE_FOR_CLASS[entry.kind]
            idx = counters.get(bridge_type, 0)
            counters[bridge_type] = idx + 1
            spec.type = bridge_type
            spec.index = idx
            specs.append(spec)
        return specs

    def _spec_for_entry(self, entry: settingdata.DeviceEntry) -> PerAreaSpec | None:
        assert self._db is not None
        if entry.kind == "M":
            device_id, area_name = entry.fields[1], entry.fields[2]
            device_name = f"MSI {entry.fields[1].split('_')[0]}"
        elif entry.kind == "V":
            device_id, area_name = entry.fields[2], None
            device_name = entry.fields[3]
        else:  # T
            device_id, area_name = entry.fields[1], None
            device_name = entry.fields[2]
        areas = self._db.areas_for_device(entry.type_code, device_id)
        chosen = None
        if area_name is not None:
            chosen = next((a for a in areas if a.display_name == area_name), None)
        elif areas:
            chosen = areas[0]
        if chosen is None:
            logger.warning("no support-DB area for %s/%s; using minimal spec",
                           entry.type_code, entry.match_key)
            chosen = self._minimal_spec(entry, device_name)
        # Copy so we never mutate the shared SupportDb-cached record.
        return dataclasses.replace(chosen, match_key=entry.match_key,
                                   device_name=device_name)

    @staticmethod
    def _minimal_spec(entry: settingdata.DeviceEntry, device_name: str) -> PerAreaSpec:
        from msi_bridge.sdk.support_db import STATIC_STYLE_ID, ui_name
        return PerAreaSpec(
            device_class=entry.type_code, match_key=entry.match_key,
            display_name=entry.match_key,
            supported_mode_ids=(STATIC_STYLE_ID,),
            supported_modes=(ui_name(STATIC_STYLE_ID),),
            default_rgb=(255, 0, 0), max_speed=2, speed_default=2,
            max_bright=10, brightness_default=10, device_name=device_name,
        )

    def _patch_entry(self, entry: settingdata.DeviceEntry, w_mode, w_r, w_g, w_b,
                     w_bright, w_speed) -> None:
        if w_mode is not None:
            entry.set_mode(w_mode)
        if w_r is not None:
            entry.set_rgb(w_r, w_g, w_b)
        if w_bright is not None:
            entry.set_brightness(w_bright)
        if w_speed is not None:
            entry.set_speed(w_speed)
        entry.validate()

    def _write_and_trigger(self, blob: str | None,
                           extra: dict[str, str] | None = None) -> None:
        try:
            for name, value in (extra or {}).items():
                self._env.set_value(name, value)
            if blob is not None:
                self._env.set_value("SettingData", blob)
            self._env.set_value("ML_UI_Apply", "True")
        except PermissionError as e:
            raise MLAPIStatusError(
                MLAPI_NOT_INITIALIZED, function="apply",
                message="registry write denied (access is denied) — the bridge "
                        "must run with administrator privileges. Start it via "
                        "tools/install-autostart.ps1 or an elevated shell.") from e
        deadline = time.monotonic() + self._ack_timeout_s
        polls = 0
        while time.monotonic() < deadline:
            if self._env.read_value("ML_UI_Apply") != "True":
                return
            polls += 1
            # A single ML_UI_Apply change fired while MSI Center is mid-sync
            # (SyncMode=3, ~2s) can be missed and is not re-read once the sync
            # completes. Re-writing "True" raises a fresh change-notification
            # so LEDKeeper2 picks it up once it's free. SettingData is left
            # untouched, so this is idempotent (no multi-apply race).
            if self._reassert_every and polls % self._reassert_every == 0:
                self._env.set_value("ML_UI_Apply", "True")
            self._sleep(0.02)
        sync = self._env.read_value("SyncMode")
        raise MLAPIStatusError(
            MLAPI_TIMEOUT, function="apply",
            message=f"ML_UI_Apply not acknowledged after {self._ack_timeout_s}s "
                    f"(SyncMode={sync!r}); MSI Center busy or not running — retry",
        )

    # ---- writes ----
    def set_area(self, spec: PerAreaSpec, *, mode_index=None, r=None, g=None,
                 b=None, brightness=None, speed=None) -> None:
        self.apply_bulk([AreaWrite(spec, mode_index, r, g, b, brightness, speed)])

    def apply_bulk(self, writes: list[AreaWrite],
                   extra: dict[str, str] | None = None) -> None:
        if self._env.read_value("CurrentPartPage") == "ALL":
            # MSI Center's "All Sync" page is active: LEDKeeper2 drives every
            # device from the synced colour and ignores the per-area
            # SettingData entries we write. Refuse clearly instead of writing
            # into the void. (Auto-leaving All Sync is fragile — Phase 3.)
            raise MLAPIStatusError(
                MLAPI_NOT_SUPPORTED, function="apply",
                message="MSI Center 'All Sync' is active; per-area control is "
                        "overridden. Disable All Sync in MSI Center to control "
                        "areas individually.")
        blob = self._env.read_value("SettingData")
        if not blob:
            raise MLAPIStatusError(MLAPI_TIMEOUT, function="apply",
                                   message="SettingData unavailable; MSI Center not running?")
        entries = settingdata.parse(blob)
        for w in writes:
            try:
                entry = settingdata.find(entries, w.spec.device_class, w.spec.match_key)
            except KeyError as e:
                raise MLAPIStatusError(MLAPI_DEVICE_NOT_FOUND, function="apply",
                                       message=str(e)) from e
            self._patch_entry(entry, w.mode_index, w.r, w.g, w.b,
                              w.brightness, w.speed)
        new_blob = settingdata.build(entries)
        changed = new_blob != blob
        if not changed and not extra:
            # Nothing changed and no sub-param writes. LEDKeeper2 ignores an
            # unchanged SettingData and never resets ML_UI_Apply (re-sending the
            # same colour would hang), so treat it as an idempotent no-op.
            logger.info("apply: nothing changed; no-op")
            return
        self._write_and_trigger(new_blob if changed else None, extra)

    # ---- reads ----
    def live_state_snapshot(self) -> list[LiveArea]:
        blob = self._env.read_value("SettingData")
        if not blob:
            return []
        entries = settingdata.parse(blob)
        by_key = {(e.kind, e.match_key): e for e in entries}
        out: list[LiveArea] = []
        for spec in self._areas:
            entry = by_key.get((spec.device_class[0], spec.match_key))
            if entry is None:
                continue
            out.append(LiveArea(
                type=spec.type, index=spec.index, mode_index=entry.mode,
                r=entry.r, g=entry.g, b=entry.b, rgb_mode=entry.rgb_mode,
                speed=entry.speed, brightness=entry.brightness,
            ))
        return out

    def read_param_state(self, specs: list[PerAreaSpec]) -> dict[tuple[str, int], dict]:
        """Decode each area's current sub-param values from the registry."""
        return {spec.key: subparams.decode_params(spec, self._env.read_value)
                for spec in specs}
