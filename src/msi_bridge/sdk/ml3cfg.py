"""ML3.cfg — MSI Center's All-Sync profile INI.

A plaintext Win32 INI at <windir-drive>\\MSI\\MSI Center\\Mystic Light\\Profile\\
ML3.cfg, read/written by LEDKeeper2 via Get/WritePrivateProfileString (UTF-8).
The daemon streams the synced colour/animation from the one [list_<Mode>]
section whose ListString is non-empty (Class_INI.cs, CAllSync_Handler.cs).
"""
from __future__ import annotations

import os
from typing import Protocol

# Every [list_<Mode>] section LEDKeeper2's Read_AllSync consults
# (CAllSync_Handler.cs:537-647) plus the list_Steady mirror MSI writes for
# NoAnimation. We must clear ALL of them on a set/leave so a section left
# non-empty by a previous MSI Center state can't override our chosen mode
# (the daemon picks the highest-priority non-empty section). The bridge-
# supported modes (allsync.MODES sections) are listed first so read_synced
# resolves them before the unsupported-but-clearable extras; list_Steady is
# last and skipped by read_synced (it mirrors list_NoAnimation).
_SECTIONS = ["list_Off", "list_Rainbow", "list_NoAnimation", "list_Breathing",
             "list_CPUTemp", "list_Flashing", "list_ColorShift", "list_Music",
             "list_Lapped", "list_Marquee", "list_Movie", "list_Sequence",
             "list_CustomSteady", "list_Steady"]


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
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        buf = ctypes.create_unicode_buffer(1024)
        # lpDefault "" = no default; an absent key yields n=0 -> "" (not None),
        # matching FakeMl3Cfg's empty-string contract for absent keys.
        n = kernel32.GetPrivateProfileStringW(
            section, key, "", buf, len(buf), self.path)
        return buf[:n]

    def write(self, section: str, key: str, value: str) -> None:
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        ok = kernel32.WritePrivateProfileStringW(
            section, key, value, self.path)
        if not ok:
            raise OSError(ctypes.get_last_error(),
                          f"WritePrivateProfileStringW failed for {self.path}")


def clear_all(cfg: Ml3Cfg) -> None:
    """Empty every section's ListString so no mode streams (used by set_synced
    before setting one, and by the backend's disable_allsync)."""
    for s in _SECTIONS:
        cfg.write(s, "ListString", "")


def set_synced(cfg: Ml3Cfg, section: str, tokens: list[str],
               rgb: tuple[int, int, int] | None) -> None:
    """Put the synced device tokens (+ optional colour) into `section`, clearing
    every other section's ListString so only one mode streams."""
    clear_all(cfg)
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
            # Absent keys are None (fake) or "" (real backend); both falsy.
            # Modes without a colour (list_Rainbow/list_Off/...) have no Color*.
            rgb = (int(r), int(g), int(b)) if r and g and b else None
            return s, rgb
    return None, None
