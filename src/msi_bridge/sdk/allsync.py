"""All-Sync (cross-device colour sync) logic — pure, no I/O.

Codecs for AllSyncChan segments + ML3.cfg device tokens + SyncStatus, the
reduced All-Sync mode table, and per-mode parameters. Verified in
docs/superpowers/specs/2026-06-07-all-sync-design.md and the 2026-06-07
investigation notes.
"""
from __future__ import annotations

from dataclasses import dataclass

from msi_bridge.sdk import settingdata

TYPE_FOR_CLASS = {"M": "MSI_MB", "V": "MSI_VGA", "T": "MSI_DRAM"}
BUTTON_FOR_CLASS = {"M": "Style_Button_MB", "V": "Style_Button_VGA",
                    "T": "Style_Button_DRAM"}
ABL_SEGMENT = "Style_Button_ABLdevice|ABLdevice|0|1"


@dataclass
class Segment:
    button: str
    key: str
    start: int
    count: int

    @classmethod
    def parse_one(cls, s: str) -> "Segment":
        parts = s.split("|")
        return cls(parts[0], parts[1], int(parts[2]), int(parts[3]))

    def render(self) -> str:
        return f"{self.button}|{self.key}|{self.start}|{self.count}"


def parse_chan(chan: str) -> list[Segment]:
    return [Segment.parse_one(s) for s in chan.split(",") if s]


def render_chan(segs: list[Segment]) -> str:
    """Comma-terminated, as MSI Center writes it (trailing comma)."""
    return "".join(s.render() + "," for s in segs)


def synced_keys(chan: str) -> set[str]:
    return {s.key for s in parse_chan(chan) if s.key != "ABLdevice"}


def remove_keys(segs: list[Segment], keys: set[str]) -> list[Segment]:
    return [s for s in segs if s.key not in keys]


def device_key_for_entry(entry: settingdata.DeviceEntry) -> str:
    """The AllSyncChan segment key for a SettingData entry: MB uses the board
    key (field[1]); VGA/RAM use the match_key."""
    if entry.kind == "M":
        return entry.fields[1]
    return entry.match_key


@dataclass(frozen=True)
class ModeInfo:
    name: str
    index: int        # CurrentAllSyncStyleIndex
    section: str      # ML3.cfg [list_<section>]
    param: str | None  # "color" | "cpu_temp" | "music" | None


# AllSyncStyleMB800 (MainWindow.cs:62-73); MLG (idx 8) excluded — board-gated,
# not this rig (UC_Panel_Sync.cs:111-124).
MODES = [
    ModeInfo("Off", 0, "list_Off", None),
    ModeInfo("Wave", 1, "list_Rainbow", None),
    ModeInfo("Steady", 2, "list_NoAnimation", "color"),
    ModeInfo("Breath", 3, "list_Breathing", "color"),
    ModeInfo("CPUTemp", 4, "list_CPUTemp", "cpu_temp"),
    ModeInfo("Flashing", 5, "list_Flashing", "color"),
    ModeInfo("ColorCycle", 6, "list_ColorShift", None),
    ModeInfo("Music", 7, "list_Music", "music"),
]
MODE_BY_NAME = {m.name: m for m in MODES}
