"""ML3.cfg — MSI Center's All-Sync profile INI.

A plaintext Win32 INI at <windir-drive>\\MSI\\MSI Center\\Mystic Light\\Profile\\
ML3.cfg, read/written by LEDKeeper2 via Get/WritePrivateProfileString (UTF-8).
The daemon streams the synced colour/animation from the one [list_<Mode>]
section whose ListString is non-empty (Class_INI.cs, CAllSync_Handler.cs).
"""
from __future__ import annotations

import os
from typing import Protocol

# The sections the daemon can stream from (allsync.MODES sections) + the Steady
# mirror. Order matters: read_synced returns the first non-empty one.
_SECTIONS = ["list_Off", "list_Rainbow", "list_NoAnimation", "list_Breathing",
             "list_CPUTemp", "list_Flashing", "list_ColorShift", "list_Music",
             "list_Steady"]


class Ml3Cfg(Protocol):
    path: str
    def read(self, section: str, key: str) -> str | None: ...
    def write(self, section: str, key: str, value: str) -> None: ...


def _ml3_path() -> str:
    drive = (os.environ.get("WINDIR", "C:\\"))[:3]
    return drive + "MSI\\MSI Center\\Mystic Light\\Profile\\ML3.cfg"


class KernelMl3Cfg:
    """Real ML3.cfg via kernel32 Get/WritePrivateProfileStringW (UTF-8 INI)."""

    def __init__(self, path: str | None = None) -> None:
        self.path = path or _ml3_path()

    def read(self, section: str, key: str) -> str | None:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetPrivateProfileStringW(
            section, key, "\0", buf, len(buf), self.path)
        return buf[:n] if n >= 0 else None

    def write(self, section: str, key: str, value: str) -> None:
        import ctypes
        ok = ctypes.windll.kernel32.WritePrivateProfileStringW(
            section, key, value, self.path)
        if not ok:
            raise OSError(ctypes.get_last_error(),
                          f"WritePrivateProfileStringW failed for {self.path}")


def set_synced(cfg: Ml3Cfg, section: str, tokens: list[str],
               rgb: tuple[int, int, int] | None) -> None:
    """Put the synced device tokens (+ optional colour) into `section`, clearing
    every other section's ListString so only one mode streams."""
    for s in _SECTIONS:
        cfg.write(s, "ListString", "")
    listing = ",".join(tokens)
    cfg.write(section, "ListString", listing)
    if rgb is not None:
        cfg.write(section, "ColorR", str(rgb[0]))
        cfg.write(section, "ColorG", str(rgb[1]))
        cfg.write(section, "ColorB", str(rgb[2]))
    if section == "list_NoAnimation":   # Steady: MSI writes a list_Steady mirror
        cfg.write("list_Steady", "ListString", listing)
        if rgb is not None:
            cfg.write("list_Steady", "ColorR", str(rgb[0]))
            cfg.write("list_Steady", "ColorG", str(rgb[1]))
            cfg.write("list_Steady", "ColorB", str(rgb[2]))


def strip_device(cfg: Ml3Cfg, token: str) -> None:
    """Remove one device token from every section's ListString (auto-free)."""
    for s in _SECTIONS:
        cur = cfg.read(s, "ListString")
        if not cur:
            continue
        kept = [t for t in cur.split(",") if t and t != token]
        cfg.write(s, "ListString", ",".join(kept))


def read_synced(cfg: Ml3Cfg) -> tuple[str | None, tuple[int, int, int] | None]:
    """The first section with a non-empty ListString and its colour (if any)."""
    for s in _SECTIONS:
        if s == "list_Steady":
            continue   # mirror of NoAnimation; don't double-report
        listing = cfg.read(s, "ListString")
        if listing:
            r, g, b = (cfg.read(s, "ColorR"), cfg.read(s, "ColorG"),
                       cfg.read(s, "ColorB"))
            rgb = ((int(r), int(g), int(b)) if r is not None and g is not None
                   and b is not None else None)
            return s, rgb
    return None, None
