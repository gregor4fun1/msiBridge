"""Locate, decrypt, and parse MSI Center's 'Mystic Light Online Data.dat'
support-device database into per-area specs.

Crypto (reproduced from SyncData.C_Encrypt; see the format doc):
    KEY  = format(232345599, "X")          # "DD94FFF"
    key  = SHA256(UTF8(KEY))               # 32 bytes
    iv   = MD5   (UTF8(KEY))               # 16 bytes
    AES-256-CBC, PKCS7; file = b"!!MSI!!" + base64(ciphertext)

The mode integer in a SettingData entry is the zero-based INDEX into the
area's style list parsed here — NOT a global enum value. Display names are
best-effort/cosmetic (see the plan's "mode integer is an index" note).
"""
from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

CRYPTO_KEY = format(232345599, "X")  # "DD94FFF"
STATIC_STYLE_ID = 0x15
_RANGE_RE = re.compile(r"^(\d+)\+(\d+)$")
_HEX_RE = re.compile(r"^[0-9A-Fa-f]+$")

DAT_CANDIDATES = [
    Path(r"C:\Program Files (x86)\MSI\MSI Center\Mystic Light\Mystic Light Online Data.dat"),
    Path(r"C:\Program Files (x86)\MSI\MSI Center\Data\Mystic Light Online Data.dat"),
]

# EnumStyle id (decimal) -> C# enum name. Reproduced from EnumStyle.cs via
# the format doc's catalogue. Used for cosmetic display only; the bridge
# controls LEDs by INDEX. Niche/high-range IDs are best-effort.
ENUM_STYLE_NAMES: dict[int, str] = {
    0: "NULL", 1: "Default", 19: "Off", 21: "NoAnimation", 27: "Breathing",
    28: "Flashing", 29: "Marquee", 30: "Doubleflashing", 31: "Random",
    32: "Viper", 33: "RainbowFlashing", 34: "RainbowDoubleflashing",
    35: "Breath", 36: "Radar", 37: "Horizon", 38: "Reactive", 39: "Beat",
    40: "Whirlpool", 41: "Customize", 42: "Overlap", 43: "Rainbow",
    44: "Flame", 45: "Lava", 46: "Weather", 47: "MAVERIK", 48: "EVA",
    49: "ColorSwitch", 50: "MonsterHunter", 64: "GAMING", 65: "Stack",
    66: "Wave", 67: "Rainbow", 68: "Meteor", 69: "Lightning", 70: "CPUTemp",
    71: "Music", 72: "Shining", 73: "Heartbeat", 74: "Jumping", 75: "Magic",
    76: "Dance", 77: "Extending", 78: "Laminating", 79: "Rhythm",
    80: "Wriggling", 81: "Lasting", 82: "REACTOR", 83: "YOYO",
    84: "FIREWHEEL", 85: "HEARTOFSTEEL", 86: "ADDRESSABLE",
    87: "JRAINBOW_Marquee", 88: "JRAINBOW_Meteor", 89: "JRAINBOW_Stack",
    90: "JRAINBOW_Rainbow", 96: "Patrolling", 97: "Streaming", 98: "FadeIn",
    99: "Flowing", 100: "Whirling", 101: "Twisting", 102: "Crossing",
    103: "ColourFusion", 104: "SingleOverlay", 105: "ColourOverlay",
    106: "LightningStrike", 112: "ColorCycle", 113: "Spiral", 114: "Ripple",
    115: "CrossMode", 116: "RainDrop", 117: "StarEffect", 118: "GameSnake",
    119: "ColorShift", 120: "FastMeteor", 121: "SlowMeteor", 127: "Sidetrack",
    128: "Dimming", 129: "Snake", 130: "Word", 131: "Backandforth",
    135: "Spectrum", 136: "Static", 137: "Dominoeffect", 138: "Twinkling",
    139: "Close", 140: "Aurora", 141: "Kaleidoscope", 142: "Bricks",
    143: "Waterfall", 144: "Pendulum", 145: "Gradient", 146: "Audio",
    147: "ColorRing", 148: "Planetary", 149: "DoubleMeteor", 150: "Energy",
    151: "Adagio", 152: "Explosion", 153: "Shrink", 154: "Floating",
    155: "Crossrange", 156: "FadingFootprints", 157: "BreathingCycle",
    158: "FlashingCycle", 159: "Touch", 165: "MusicConcert",
    166: "MusicMusic", 167: "MusicRecreation", 168: "Disco",
    169: "StarLight", 170: "Laser", 171: "Comet", 172: "Wheel",
    173: "BouncyBall",
    # JCORSAIR_* block (192..200) — best-effort ordering.
    192: "JCORSAIR_Blink", 193: "JCORSAIR_Clock", 194: "JCORSAIR_ColorPulse",
    195: "JCORSAIR_ColorShift", 196: "JCORSAIR_ColorWave",
    197: "JCORSAIR_Marquee", 198: "JCORSAIR_Rainbow",
    199: "JCORSAIR_RainbowWave", 200: "JCORSAIR_Visor",
}

# Marquee1..5 (122..126) — generic names so lookups never KeyError.
for _i in range(122, 127):
    ENUM_STYLE_NAMES.setdefault(_i, f"Marquee{_i - 121}")

UI_OVERRIDES = {0x13: "Disable", 0x15: "Static"}  # 19 / 21


def ui_name(style_id: int) -> str:
    if style_id in UI_OVERRIDES:
        return UI_OVERRIDES[style_id]
    return ENUM_STYLE_NAMES.get(style_id, f"Style_0x{style_id:02X}")


def decrypt(blob: bytes) -> str:
    if blob[:7] != b"!!MSI!!":
        raise ValueError(f"unexpected magic {blob[:7]!r}; not an MSI .dat?")
    ct = base64.b64decode(blob[7:].decode("ascii", errors="ignore").strip())
    key = hashlib.sha256(CRYPTO_KEY.encode("utf-8")).digest()
    iv = hashlib.md5(CRYPTO_KEY.encode("utf-8")).digest()
    dec = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
    unpad = padding.PKCS7(128).unpadder()
    plain = unpad.update(dec.update(ct) + dec.finalize()) + unpad.finalize()
    return plain.decode("utf-8")


def _parse_style_list(area_fields: list[str]) -> list[int]:
    """Pick the field that is the style list: all-hex, even length, the most
    2-char chunks recognised as EnumStyle IDs."""
    best: list[int] = []
    best_known = -1
    for fld in area_fields:
        if len(fld) < 2 or len(fld) % 2 or not _HEX_RE.match(fld):
            continue
        chunks = [int(fld[i:i + 2], 16) for i in range(0, len(fld), 2)]
        known = sum(1 for c in chunks if c in ENUM_STYLE_NAMES)
        # Prefer the longest list that is mostly-known; tie-break on length.
        score = (known, len(chunks))
        if score > (best_known, len(best)):
            best, best_known = chunks, known
    return best


def _parse_ranges(area_fields: list[str]) -> tuple[tuple[int, int], tuple[int, int]]:
    ranges = []
    for fld in area_fields:
        m = _RANGE_RE.match(fld)
        if m:
            ranges.append((int(m.group(1)), int(m.group(2))))
    speed = ranges[0] if len(ranges) >= 1 else (2, 2)
    bright = ranges[1] if len(ranges) >= 2 else (0, 0)
    return speed, bright


def _parse_default_rgb(area_fields: list[str], style_hex: str) -> tuple[int, int, int]:
    for fld in area_fields:
        if fld == style_hex:
            continue
        if len(fld) == 6 and _HEX_RE.match(fld):
            return (int(fld[0:2], 16), int(fld[2:4], 16), int(fld[4:6], 16))
    return (255, 0, 0)


@dataclass
class PerAreaSpec:
    device_class: str
    match_key: str
    display_name: str
    supported_mode_ids: tuple[int, ...]
    supported_modes: tuple[str, ...]
    default_rgb: tuple[int, int, int]
    max_speed: int
    speed_default: int
    max_bright: int
    brightness_default: int
    type: str = ""        # filled by the backend
    index: int = -1       # filled by the backend
    device_name: str = ""  # filled by the backend

    @property
    def key(self) -> tuple[str, int]:
        return (self.type, self.index)

    @property
    def static_mode_index(self) -> int | None:
        try:
            return self.supported_mode_ids.index(STATIC_STYLE_ID)
        except ValueError:
            return None

    def mode_index_for(self, style: str) -> int | None:
        low = style.lower()
        for i, name in enumerate(self.supported_modes):
            if name.lower() == low:
                return i
        for i, sid in enumerate(self.supported_mode_ids):
            if ENUM_STYLE_NAMES.get(sid, "").lower() == low:
                return i
        return None


def _build_area(device_class: str, raw_area: str) -> PerAreaSpec:
    fields = raw_area.split(",")
    display_name = fields[0]
    style_ids = _parse_style_list(fields[1:])
    style_hex = "".join(f"{c:02X}" for c in style_ids)
    (smax, sdef), (bmax, bdef) = _parse_ranges(fields[1:])
    rgb = _parse_default_rgb(fields[1:], style_hex)
    return PerAreaSpec(
        device_class=device_class,
        match_key=display_name,           # overwritten per-class by caller
        display_name=display_name,
        supported_mode_ids=tuple(style_ids),
        supported_modes=tuple(ui_name(c) for c in style_ids),
        default_rgb=rgb,
        max_speed=smax, speed_default=sdef,
        max_bright=bmax, brightness_default=bdef,
    )


@dataclass
class SupportDb:
    _records: dict[tuple[str, str], list[PerAreaSpec]] = field(default_factory=dict)

    @classmethod
    def load(cls, dat_path: Path | None = None) -> "SupportDb":
        path = dat_path
        if path is None:
            path = next((p for p in DAT_CANDIDATES if p.is_file()), None)
        if path is None or not Path(path).is_file():
            raise FileNotFoundError(
                "Mystic Light Online Data.dat not found; is MSI Center installed?"
            )
        return cls.from_text(decrypt(Path(path).read_bytes()))

    @classmethod
    def from_text(cls, text: str) -> "SupportDb":
        records: dict[tuple[str, str], list[PerAreaSpec]] = {}
        started = False
        for raw in text.replace("\r\n", "\n").split("\n"):
            if "[SyncData]" in raw:
                started = True
                continue
            if not started:
                continue
            line = raw.strip()
            if not line or "|" not in line:
                continue
            parts = line.split("|")
            if len(parts) < 4:
                continue
            device_class, device_id = parts[0], parts[1]
            if device_class[0] not in ("M", "V", "T"):
                continue
            areas = [_build_area(device_class, a) for a in parts[3:] if a]
            for spec in areas:
                # Per-class match key: M/V keep the SettingData match field
                # (area name / pnp id); T matches on the device id.
                if device_class[0] == "T":
                    spec.match_key = device_id
                elif device_class[0] == "V":
                    spec.match_key = device_id
                else:
                    spec.match_key = spec.display_name
            records[(device_class, device_id)] = areas
        return cls(records)

    def areas_for_device(self, device_class: str, device_id: str) -> list[PerAreaSpec]:
        return self._records.get((device_class, device_id), [])
