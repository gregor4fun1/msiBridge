"""All-Sync (cross-device colour sync) logic — pure, no I/O.

Codecs for AllSyncChan segments + ML3.cfg device tokens + SyncStatus, the
reduced All-Sync mode table, and per-mode parameters. Verified in
docs/superpowers/specs/2026-06-07-all-sync-design.md and the 2026-06-07
investigation notes.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from msi_bridge.mystic_light.sdk import settingdata, subparams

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


@dataclass
class SyncDevice:
    type: str          # "MSI_MB" / "MSI_VGA" / "MSI_DRAM"
    device_class: str  # "M01" / "V01" / "T01"
    key: str
    start: int         # first global List_PartItem index
    count: int         # area count
    gpu_index: int | None = None  # V only: SettingData field[1]


def build_sync_devices(entries: list[settingdata.DeviceEntry]) -> list[SyncDevice]:
    """Group SettingData entries into per-device records in List_PartItem order.

    Consecutive entries sharing (kind, device-key) are one device; `start` is
    the running global area index.
    """
    devices: list[SyncDevice] = []
    idx = 0
    for entry in entries:
        key = device_key_for_entry(entry)
        if (devices and devices[-1].key == key
                and devices[-1].device_class == entry.type_code):
            devices[-1].count += 1
        else:
            gpu_index = int(entry.fields[1]) if entry.kind == "V" else None
            devices.append(SyncDevice(
                type=TYPE_FOR_CLASS[entry.kind], device_class=entry.type_code,
                key=key, start=idx, count=1, gpu_index=gpu_index))
        idx += 1
    return devices


def segment_for(device: SyncDevice) -> Segment:
    return Segment(BUTTON_FOR_CLASS[device.device_class[0]], device.key,
                   device.start, device.count)


def ml3_token(device: SyncDevice) -> str:
    if device.device_class[0] == "V":
        return f"{device.key}|{device.gpu_index}"
    return device.key


def sync_status(devices: list[SyncDevice]) -> str:
    focus: list[int] = []
    for d in devices:
        focus.extend(range(d.start, d.start + d.count))
    tags = [f"{d.device_class}1{d.start}" for d in devices]
    return ",".join(str(i) for i in focus) + "|" + ",".join(tags)


def build_chan(devices: list[SyncDevice]) -> str:
    """AllSyncChan for the chosen synced devices, with the ABL tail appended."""
    segs = [segment_for(d) for d in devices] + [Segment.parse_one(ABL_SEGMENT)]
    return render_chan(segs)


Reader = Callable[[str], "str | None"]


class AllSyncParamError(ValueError):
    """An invalid All-Sync mode parameter value."""


def params_for(mode: str) -> str | None:
    m = MODE_BY_NAME.get(mode)
    return m.param if m else None


def _rgb_ok(c: Any) -> bool:
    return (isinstance(c, (list, tuple)) and len(c) == 3
            and all(isinstance(x, int) and 0 <= x <= 255 for x in c))


# ---- color (Steady / Breath / Flashing) ----
def _color_validate(v: Any) -> None:
    if not _rgb_ok(v):
        raise AllSyncParamError("color must be [r,g,b] in 0..255")


def _color_encode(v: Any) -> tuple[tuple[int, int, int] | None, dict[str, str]]:
    r, g, b = v
    return (r, g, b), {"CurrentAllSyncR": str(r), "CurrentAllSyncG": str(g),
                       "CurrentAllSyncB": str(b)}


def _color_decode(ml3_rgb, read: Reader) -> Any:
    return list(ml3_rgb) if ml3_rgb is not None else None


# ---- cpu_temp (CPUTemp) ----
def _cpu_temp_validate(v: Any) -> None:
    subparams.CPU_TEMP.validate(v)   # {colors:[3xRGB], thresholds:[3 ints 0..127]}


def _cpu_temp_encode(v: Any) -> tuple[None, dict[str, str]]:
    csv = "".join(f"{c[0]},{c[1]},{c[2]}," for c in v["colors"])
    out = {"MultiColorsAllsync_CPUTemp": csv}
    for i, t in enumerate(v["thresholds"]):
        out[f"Allsync_CPUTemp{i}"] = str(t)
    return None, out


def _cpu_temp_decode(ml3_rgb, read: Reader) -> Any:
    raw = read("MultiColorsAllsync_CPUTemp")
    thr = [read(f"Allsync_CPUTemp{i}") for i in range(3)]
    if not raw or any(t is None for t in thr):
        return None
    nums = [int(x) for x in raw.split(",") if x != ""][:9]
    colors = [nums[i:i + 3] for i in range(0, 9, 3)]
    return {"colors": colors, "thresholds": [int(t) for t in thr]}


# ---- music (Music) ----
def _music_validate(v: Any) -> None:
    if not isinstance(v, dict):
        raise AllSyncParamError("music must be an object")
    if not isinstance(v.get("rainbow"), bool):
        raise AllSyncParamError("music.rainbow must be a bool")
    colors = v.get("colors")
    toggles = v.get("toggles")
    if not isinstance(colors, list) or len(colors) != 4 or not all(_rgb_ok(c) for c in colors):
        raise AllSyncParamError("music.colors must be exactly 4 [r,g,b] in 0..255")
    if (not isinstance(toggles, list) or len(toggles) != 4
            or not all(isinstance(t, bool) for t in toggles)):
        raise AllSyncParamError("music.toggles must be exactly 4 bools")


def _music_encode(v: Any) -> tuple[None, dict[str, str]]:
    colors_csv = "".join(f"{c[0]},{c[1]},{c[2]}," for c in v["colors"])
    toggles_csv = "".join(("True" if t else "False") + "," for t in v["toggles"])
    return None, {
        "Allsync_MusicRainbow": "True" if v["rainbow"] else "False",
        "Allsync_MultiColors": colors_csv,
        "AllSync_MusicToggles": toggles_csv,
    }


def _music_decode(ml3_rgb, read: Reader) -> Any:
    rainbow = read("Allsync_MusicRainbow")
    colors_raw = read("Allsync_MultiColors")
    toggles_raw = read("AllSync_MusicToggles")
    if rainbow is None or not colors_raw or not toggles_raw:
        return None
    nums = [int(x) for x in colors_raw.split(",") if x != ""][:12]
    colors = [nums[i:i + 3] for i in range(0, 12, 3)]
    toggles = [t == "True" for t in toggles_raw.split(",") if t != ""][:4]
    return {"rainbow": rainbow == "True", "colors": colors, "toggles": toggles}


_PARAMS = {
    "color": (_color_validate, _color_encode, _color_decode, lambda: [255, 0, 0]),
    "cpu_temp": (_cpu_temp_validate, _cpu_temp_encode, _cpu_temp_decode,
                 lambda: {"colors": [[0, 255, 0], [0, 0, 255], [255, 0, 0]],
                          "thresholds": [50, 70, 90]}),
    "music": (_music_validate, _music_encode, _music_decode,
              lambda: {"rainbow": True,
                       "colors": [[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]],
                       "toggles": [True, True, True, True]}),
}


def encode_param(kind: str, value: Any) -> tuple[tuple[int, int, int] | None, dict[str, str]]:
    validate, encode, _decode, _default = _PARAMS[kind]
    validate(value)
    return encode(value)


def decode_param(kind: str, ml3_rgb, read: Reader) -> Any:
    return _PARAMS[kind][2](ml3_rgb, read)


def param_default(kind: str) -> Any:
    return _PARAMS[kind][3]()
