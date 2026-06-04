"""Pure wire-protocol builders for the MSI Mystic Light USB-HID protocol.

Reference: docs/superpowers/notes/2026-06-04-wire-protocol.md.
No I/O -- all functions are pure byte-buffer transformations.

The protocol is a single 185-byte HID feature report (Report ID 0x52).
Each LED area occupies a 9-byte slot at the offset given by Enum_LEDArea;
``patch_style`` and ``patch_color`` write into the right offsets.
``patch_clear_sync_bits`` is mandatory -- without it the firmware silently
echoes OnboardLED's mode onto JRAINBOW1/2, JCORSAIR, JPIPE1/2 and JRGB1.
"""
from __future__ import annotations

VID: int = 0x1462
PID: int = 0x7D93
REPORT_ID: int = 0x52
FRAME_LENGTH: int = 185
BRIGHTNESS_MAX: int = 10
SPEED_MAX: int = 2
COLOR_SELECTION_USER: int = 1
COLOR_SELECTION_RAINBOW: int = 0

# Full Enum_LightingMode from MSI_7B10Led.cs. Modes 0..36 are accepted by the
# SDK; modes 37..40 are LEDKeeper2-only extensions but the firmware on the
# MS-7D93 accepts them when sent via a raw feature report. We mirror LEDKeeper2.
LIGHTING_MODES: dict[str, int] = {
    "Disable": 0,
    "NoAnimation": 1,
    "Breathing": 2,
    "Flashing": 3,
    "DoubleFlashing": 4,
    "Lighting": 5,
    "MSIMarquee": 6,
    "Meteor": 7,
    "WaterDrop": 8,
    "MSIRainbow": 9,
    "POP": 10,
    "RAP": 11,
    "JAZZ": 12,
    "Play": 13,
    "Movie": 14,
    "ColorRing": 15,
    "Planetary": 16,
    "DoubleMeteor": 17,
    "Energy": 18,
    "Blink": 19,
    "Clock": 20,
    "ColorPulse": 21,
    "ColorShift": 22,
    "ColorWave": 23,
    "Marquee": 24,
    "Rainbow": 25,
    "RainbowWave": 26,
    "Visor": 27,
    "JRainbow": 28,
    "RainbowFlahing": 29,  # [sic] -- typo preserved from SDK Enum_LightingMode
    "RainbowDoubleFlashing": 30,
    "Random": 31,
    "FANControl": 32,
    "Disable2": 33,
    "ColorRingFlashing": 34,
    "ColorRingDoubleFlashing": 35,
    "Stack": 36,
    # LEDKeeper2-only extensions (SDK Set_StyleSetting clamps at 36):
    "CorsairiQUE": 37,
    "Fire": 38,
    "Lava": 39,
    "MixEffect": 40,
}

AREA_OFFSETS: dict[str, int] = {
    "JRGB1": 0x01,
    "JPIPE1": 0x0B,
    "JPIPE2": 0x15,
    "JRAINBOW1": 0x1F,
    "JRAINBOW2": 0x2A,
    "JCORSAIR": 0x35,
    "JCORSAIR_OuterLL120": 0x40,
    "OnboardLED": 0x4A,
    "OnBoardLED1": 0x54,
    "JPIPE3": 0x54,  # alias of OnBoardLED1
    "OnBoardLED2": 0x5E,
    "OnBoardLED3": 0x68,
    "OnBoardLED4": 0x72,
    "OnBoardLED5": 0x7C,
    "JAF1": 0x7C,  # alias of OnBoardLED5
    "OnBoardLED6": 0x86,
    "OnBoardLED7": 0x90,
    "OnBoardLED8": 0x9A,
    "OnBoardLED9": 0xA4,
    "OnBoardLED10": 0xAE,
    "JRGB2": 0xAE,  # alias of OnBoardLED10
}

ALL_AREA_OFFSETS: list[int] = sorted(set(AREA_OFFSETS.values()))

FEATURE_DATA_DEFAULT: bytes = bytes([
    # [0]=ReportID, [1..9]=JRGB1, [10] gap, [11..19]=JPIPE1
    0x52, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    0x00, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [20]=JPIPE1 cycle, [21..29]=JPIPE2
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [30]=JPIPE2 cycle, [31..39]=JRAINBOW1
    0x03, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00, 0x80,
    # [40] gap, [41]=JRAINBOW1 LED count, [42..49]=JRAINBOW2 (partial)
    0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF, 0x00,
    # [50]=JRAINBOW2 colorSel, [51] gap, [52]=JRAINBOW2 LED count, [53..59]=JCORSAIR
    0x80, 0x00, 0x14, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00, 0xFF,
    # [60..63]=JCORSAIR rest, [64..69]=JCORSAIR_OuterLL120
    0x00, 0x82, 0x4C, 0x0A, 0x01, 0xFF, 0x00, 0x00, 0x28, 0x00,
    # [70..72]=JCORSAIR_OuterLL120 rest, [73] gap, [74..79]=OnboardLED
    0xFF, 0x00, 0x80, 0x00, 0x1A, 0xFF, 0x00, 0x00, 0xA8, 0x00,
    # [80..82]=OnboardLED rest, [83]=Combine flags JPIPE3/JAF1, [84..89]=OnBoardLED1
    0xFF, 0x00, 0xBF, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    # [90..99] = trailing OnBoardLED1 + gap + OnBoardLED2 start
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    # [100..183] all-zero (OnBoardLED2..10 inert in SDK default)
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00,
    # [184] Save flag (0=volatile, 1=NVRAM)
    0x00,
])

assert len(FEATURE_DATA_DEFAULT) == FRAME_LENGTH
assert FEATURE_DATA_DEFAULT[0] == REPORT_ID
assert FEATURE_DATA_DEFAULT[42] == 0x01
assert FEATURE_DATA_DEFAULT[50] == 0x80
assert FEATURE_DATA_DEFAULT[82] == 0xBF
assert FEATURE_DATA_DEFAULT[184] == 0x00


def feature_data_default() -> bytearray:
    """Return a fresh mutable copy of the SDK default 185-byte buffer."""
    return bytearray(FEATURE_DATA_DEFAULT)


def patch_style(
    buf: bytearray,
    area: int,
    mode: int,
    speed: int,
    brightness: int,
    color_selection: int,
) -> None:
    """Mirror MSI_7B10Led.Set_StyleSetting semantics into ``buf``.

    Preserves bit 7 of buf[area+4] (used as a Combine flag on OnboardLED --
    see patch_clear_sync_bits) and only toggles bit 7 of buf[area+8] so
    packed device flags (Stripe/Fan, LL120OuterIndividual, OnboardSync,
    etc.) are untouched. Clamps mode <= 40 (LEDKeeper2 tolerance), speed
    <= 2, brightness <= 10, color_selection <= 1.
    """
    mode_clamped = min(mode, 40) & 0xFF
    speed_clamped = min(speed, SPEED_MAX) & 0x03
    brightness_clamped = min(brightness, BRIGHTNESS_MAX) & 0x1F
    color_sel_clamped = min(color_selection, 1)

    buf[area] = mode_clamped
    buf[area + 4] = (buf[area + 4] & 0x80) | (brightness_clamped << 2) | speed_clamped
    if color_sel_clamped:
        buf[area + 8] |= 0x80
    else:
        buf[area + 8] &= 0x7F


def patch_color(
    buf: bytearray,
    area: int,
    c1_r: int,
    c1_g: int,
    c1_b: int,
    c2_r: int,
    c2_g: int,
    c2_b: int,
) -> None:
    """Mirror MSI_7B10Led.Set_ColorSetting semantics into ``buf``."""
    buf[area + 1] = c1_r & 0xFF
    buf[area + 2] = c1_g & 0xFF
    buf[area + 3] = c1_b & 0xFF
    buf[area + 5] = c2_r & 0xFF
    buf[area + 6] = c2_g & 0xFF
    buf[area + 7] = c2_b & 0xFF


def patch_clear_sync_bits(buf: bytearray) -> None:
    """Clear OnboardLED's Combine/Sync flags so each LED area is driven by
    its own Set_StyleSetting/Set_ColorSetting rather than being echoed from
    OnboardLED. See the "CRITICAL gotcha" section in
    docs/superpowers/notes/2026-06-04-wire-protocol.md.
    """
    buf[78] &= 0x7F
    buf[82] = 0x80
    buf[83] = 0x00


def set_save_flag(buf: bytearray, save: bool) -> None:
    """Set buf[184] = 1 if save else 0. Always pass save=False for normal
    operation (NVRAM wear)."""
    buf[184] = 1 if save else 0


def build_single_area_frame(
    area: int,
    *,
    mode: int,
    r: int,
    g: int,
    b: int,
    brightness: int = BRIGHTNESS_MAX,
    speed: int = 1,
    color_selection: int = COLOR_SELECTION_USER,
    save: bool = False,
) -> bytes:
    """Convenience: build a complete 185-byte buffer that changes only one
    LED area, starting from the SDK default. Both Color1 and Color2 are
    set to (r, g, b). Sync bits are cleared so the area is independent."""
    buf = feature_data_default()
    patch_style(buf, area, mode, speed, brightness, color_selection)
    patch_color(buf, area, r, g, b, r, g, b)
    patch_clear_sync_bits(buf)
    set_save_flag(buf, save)
    return bytes(buf)


def build_multi_area_frame(
    areas: list[int],
    *,
    mode: int,
    r: int,
    g: int,
    b: int,
    brightness: int = BRIGHTNESS_MAX,
    speed: int = 1,
    color_selection: int = COLOR_SELECTION_USER,
    save: bool = False,
) -> bytes:
    """Same as build_single_area_frame but writes the same (mode, color,
    brightness, speed) to MULTIPLE area offsets in one buffer. Used for
    UI-level areas like PCH that map to a list of hardware area bytes."""
    buf = feature_data_default()
    for area in areas:
        patch_style(buf, area, mode, speed, brightness, color_selection)
        patch_color(buf, area, r, g, b, r, g, b)
    patch_clear_sync_bits(buf)
    set_save_flag(buf, save)
    return bytes(buf)
