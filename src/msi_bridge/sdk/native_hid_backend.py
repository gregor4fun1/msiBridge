"""Direct USB-HID backend for MSI Mystic Light. Stock 64-bit Python; no
MSI runtime required.

Runtime prerequisite: stop ``Mystic_Light_Service`` and ``MSI_Center_Service``
before initialize(). Both Win32 services keep writing to the device every
30-100 ms via LEDKeeper2's TimerControlMB thread, which would clobber our
state. (Documented in
docs/superpowers/notes/2026-06-04-ledkeeper2-apply-sequence.md.)

Per-board area maps (UI-level areas like PCH that span multiple hardware
offsets) live in the controller, NOT here. This backend takes either a
single int offset or a list of int offsets and writes all of them within
one 185-byte feature report + one HidD_SetFeature call.
"""
from __future__ import annotations

import logging
import re
import subprocess
from typing import Any

import hid  # type: ignore[import-untyped]

from msi_bridge.sdk.native_hid_protocol import (
    BRIGHTNESS_MAX,
    COLOR_SELECTION_USER,
    PID,
    SPEED_MAX,
    VID,
    feature_data_default,
    patch_clear_sync_bits,
    patch_color,
    patch_style,
    set_save_flag,
)

__all__ = [
    "ALL_AREAS",
    "BOARD_AREAS",
    "BRIGHTNESS_MAX",
    "COLOR_SELECTION_USER",
    "NativeHidBackend",
    "PID",
    "SPEED_MAX",
    "VID",
    "areas_for_board",
]

logger = logging.getLogger("msi_bridge.native_hid")


# -----------------------------------------------------------------
# Per-board LED-area maps.
#
# A UI-level area like "PCH" maps to one or more hardware-offset bytes in
# the 185-byte feature report. ``ALL_AREAS`` is the fallback list of every
# unique LED-area byte observed in MSI's own Enum_LEDArea -- used for boards
# we haven't verified yet so the bridge can still expose something probeable.
# ``BOARD_AREAS`` is the per-PID curated grouping (one UI tile maps to a
# byte-group that gets written together in one feature-report frame).
#
# Source-of-truth for ``BOARD_AREAS`` entries: MSI Center's own
# ``Mystic Light Online Data.dat``, decrypted (AES-CBC, key derived from
# "DD8127F"). See tools/decrypt_msi_data.py.
# -----------------------------------------------------------------

ALL_AREAS: list[tuple[int, str]] = [
    (0x01, "JRGB1"),
    (0x0B, "JPIPE1"),
    (0x15, "JPIPE2"),
    (0x1F, "JRAINBOW1"),
    (0x2A, "JRAINBOW2"),
    (0x35, "JCORSAIR"),
    (0x40, "JCORSAIR_OuterLL120"),
    (0x4A, "OnboardLED"),
    (0x54, "JPIPE3"),         # also OnBoardLED1
    (0x5E, "OnBoardLED2"),
    (0x68, "OnBoardLED3"),
    (0x72, "OnBoardLED4"),
    (0x7C, "JAF1"),           # also OnBoardLED5
    (0x86, "OnBoardLED6"),
    (0x90, "OnBoardLED7"),
    (0x9A, "OnBoardLED8"),
    (0xA4, "OnBoardLED9"),
    (0xAE, "JRGB2"),          # also OnBoardLED10
]

BOARD_AREAS: dict[int, list[tuple[list[int], str]]] = {
    0x7D93: [  # MS-7D93 = Z790 GAMING PRO WIFI (verified against MSI's .dat)
        ([0x54, 0x5E, 0x68, 0x72], "PCH"),
        ([0x0B, 0x15, 0x35, 0xAE], "Audio Line"),
        ([0x01],                   "JRGB1"),
        ([0x1F],                   "JARGB_V2_1"),   # internal name JRAINBOW1
        ([0x2A],                   "JARGB_V2_2"),   # internal name JRAINBOW2
    ],
}


def areas_for_board(pid: int) -> list[tuple[list[int], str]]:
    """Return ``[(byte_group, friendly_name), ...]`` for the given board PID.

    Falls back to a one-byte-per-area list for unsupported boards so the
    bridge still exposes something (user can probe interactively).
    """
    if pid in BOARD_AREAS:
        return BOARD_AREAS[pid]
    return [([b], name) for b, name in ALL_AREAS]


def _baseboard_pid() -> int | None:
    """Read the MSI board's product code from WMI and parse the hex PID.

    Format: ``MS-7D93`` -> 0x7D93. Returns None if not an MSI board or
    the WMIC call fails.
    """
    try:
        r = subprocess.run(
            ["wmic", "baseboard", "get", "product", "/value"],
            capture_output=True, text=True, timeout=5,
        )
        m = re.search(r"Product=MS-([0-9A-Fa-f]{4})", r.stdout)
        if m:
            return int(m.group(1), 16)
    except Exception:
        pass
    return None


class NativeHidBackend:
    """Wrapper around cython-hidapi for direct MSI LED feature-report I/O.

    Not thread-safe -- callers must serialise concurrent access (the bridge
    uses an asyncio lock + single-worker executor for this).
    """

    def __init__(self, board_pid: int | None = None) -> None:
        self._configured_pid = board_pid
        self._detected_pid: int | None = None
        self._dev: Any = None  # hid.Device once initialized

    @property
    def initialized(self) -> bool:
        return self._dev is not None

    @property
    def board_pid(self) -> int | None:
        return self._detected_pid

    def initialize(self) -> None:
        devs = list(hid.enumerate(VID, PID))
        if not devs:
            raise RuntimeError(
                f"No MSI LED HID at VID=0x{VID:04X} PID=0x{PID:04X}. "
                "Stop Mystic_Light_Service and MSI_Center_Service "
                "before starting the bridge."
            )
        # If multiple interfaces (some boards expose a separate config HID),
        # pick the first. We've only validated on MS-7D93 which has one.
        self._dev = hid.Device(path=devs[0]["path"])
        self._detected_pid = (
            self._configured_pid or _baseboard_pid() or PID
        )
        logger.info(
            "NativeHidBackend initialised: VID=0x%04X PID=0x%04X board=0x%04X",
            VID, PID, self._detected_pid,
        )

    def release(self) -> None:
        if self._dev is None:
            return
        try:
            self._dev.close()
        finally:
            self._dev = None
            self._detected_pid = None

    def _require(self) -> None:
        if self._dev is None:
            raise RuntimeError("NativeHidBackend not initialised")

    def set_area(
        self,
        area: int | list[int],
        *,
        mode: int,
        r: int, g: int, b: int,
        brightness: int = BRIGHTNESS_MAX,
        speed: int = 1,
        color_selection: int = COLOR_SELECTION_USER,
    ) -> None:
        """Build one 185-byte buffer that patches the given area(s) with
        the requested style + colour, then send via SetFeature.

        ``area`` is one or more Enum_LEDArea offsets (the values that appear
        as keys-by-name in ``AREA_OFFSETS``). All offsets get the same
        (mode, colour, brightness, speed, color_selection). Sync bits are
        cleared so the writes are not echoed from OnboardLED.
        """
        self._require()
        offsets = [area] if isinstance(area, int) else list(area)

        buf = feature_data_default()
        rr, gg, bb = int(r) & 0xFF, int(g) & 0xFF, int(b) & 0xFF
        for off in offsets:
            patch_style(
                buf, off,
                mode=int(mode) & 0xFF,
                speed=int(speed) & 0xFF,
                brightness=int(brightness) & 0xFF,
                color_selection=int(color_selection) & 0xFF,
            )
            patch_color(buf, off, rr, gg, bb, rr, gg, bb)
        patch_clear_sync_bits(buf)
        set_save_flag(buf, False)

        n = self._dev.send_feature_report(bytes(buf))
        if n != 185:
            raise RuntimeError(
                f"send_feature_report wrote {n} bytes, expected 185"
            )
        logger.debug(
            "set_area offsets=%s mode=%d rgb=(%d,%d,%d) br=%d sp=%d cs=%d",
            [f"0x{o:02X}" for o in offsets],
            mode, r, g, b, brightness, speed, color_selection,
        )

    def set_global_switch(self, on: bool) -> None:
        """Set the global LED on/off via a 64-byte Output Report
        (Report ID 0x01, command 0xBB; array[6] = 1 or 0).

        Documented in MSI_7B10Led.cs lines 1693-1720 of the LEDKeeper2
        decomp. Optional -- not on the per-frame Apply path.
        """
        self._require()
        report = bytearray(64)
        report[0] = 0x01     # Report ID
        report[1] = 0xBB     # Set_LEDGlobal command
        report[6] = 0x01 if on else 0x00
        n = self._dev.write(bytes(report))
        if n != 64:
            raise RuntimeError(
                f"global-switch write returned {n}, expected 64"
            )
