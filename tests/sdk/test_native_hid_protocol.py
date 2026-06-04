"""Unit tests for ``msi_bridge.sdk.native_hid_protocol``.

Pure tests -- no hardware, no I/O. The gold-standard JARGB_V2_2-green
vector (test 7) matches the working I.1 PoC byte-for-byte at the changed
offsets.
"""
from __future__ import annotations

from msi_bridge.sdk.native_hid_protocol import (
    AREA_OFFSETS,
    FEATURE_DATA_DEFAULT,
    FRAME_LENGTH,
    REPORT_ID,
    build_multi_area_frame,
    build_single_area_frame,
    feature_data_default,
    patch_clear_sync_bits,
    patch_color,
    patch_style,
)


def test_feature_data_default_layout() -> None:
    assert len(FEATURE_DATA_DEFAULT) == FRAME_LENGTH == 185
    assert FEATURE_DATA_DEFAULT[0] == REPORT_ID == 0x52
    assert FEATURE_DATA_DEFAULT[42] == 0x01
    assert FEATURE_DATA_DEFAULT[50] == 0x80
    assert FEATURE_DATA_DEFAULT[82] == 0xBF
    assert FEATURE_DATA_DEFAULT[184] == 0x00


def test_feature_data_default_returns_fresh_copy() -> None:
    a = feature_data_default()
    b = feature_data_default()
    assert isinstance(a, bytearray)
    a[0] = 0xAB
    assert b[0] == 0x52
    assert FEATURE_DATA_DEFAULT[0] == 0x52


def test_patch_style_bit_packing_at_jrainbow2() -> None:
    buf = feature_data_default()
    patch_style(buf, area=42, mode=1, speed=1, brightness=10, color_selection=1)
    assert buf[42] == 1
    assert buf[46] == ((0 << 7) | (10 << 2) | 1) == 0x29
    assert buf[50] & 0x80 == 0x80


def test_patch_style_preserves_bit7_of_style_byte_for_onboardled() -> None:
    """OnboardLED's [78] packs CombineJRGB in bit 7. patch_style must keep it."""
    buf = feature_data_default()
    buf[78] = 0x80  # only the Combine bit set
    patch_style(buf, area=0x4A, mode=1, speed=0, brightness=10, color_selection=1)
    assert buf[78] == (0x80 | (10 << 2) | 0) == 0xA8


def test_patch_color_writes_both_rgb_and_leaves_style_untouched() -> None:
    buf = feature_data_default()
    original_style_byte = buf[46]
    patch_color(buf, area=42, c1_r=1, c1_g=2, c1_b=3, c2_r=4, c2_g=5, c2_b=6)
    assert buf[43] == 1
    assert buf[44] == 2
    assert buf[45] == 3
    assert buf[46] == original_style_byte
    assert buf[47] == 4
    assert buf[48] == 5
    assert buf[49] == 6


def test_patch_clear_sync_bits_zeros_the_right_bits() -> None:
    buf = feature_data_default()
    buf[78] = 0xA8  # SDK default after style write; bit7 = CombineJRGB ON
    buf[82] = 0xBF
    buf[83] = 0x00
    patch_clear_sync_bits(buf)
    assert buf[78] == 0x28
    assert buf[82] == 0x80
    assert buf[83] == 0x00


def test_build_single_area_frame_jrainbow2_green_matches_gold_vector() -> None:
    frame = build_single_area_frame(area=0x2A, mode=1, r=0, g=255, b=0)
    assert len(frame) == 185
    assert frame[0] == 0x52
    assert frame[42] == 1
    assert frame[43:46] == bytes([0, 255, 0])
    assert frame[46] == 0x29
    assert frame[47:50] == bytes([0, 255, 0])
    assert frame[50] & 0x80
    assert frame[78] == 0x28
    assert frame[82] == 0x80
    assert frame[83] == 0x00
    assert frame[184] == 0


def test_build_multi_area_frame_pch_cluster_red() -> None:
    pch_areas = [0x54, 0x5E, 0x68, 0x72]
    frame = build_multi_area_frame(pch_areas, mode=1, r=255, g=0, b=0)
    assert len(frame) == 185
    assert frame[0] == 0x52
    for area in pch_areas:
        assert frame[area] == 1
        assert frame[area + 1] == 255
        assert frame[area + 2] == 0
        assert frame[area + 3] == 0
        assert frame[area + 4] == 0x29
        assert frame[area + 5] == 255
        assert frame[area + 8] & 0x80 == 0x80
    # JARGB_V2_2 left at default
    assert frame[0x2A] == FEATURE_DATA_DEFAULT[0x2A]
    assert frame[0x2A + 1:0x2A + 4] == FEATURE_DATA_DEFAULT[0x2A + 1:0x2A + 4]
    # Sync bits cleared
    assert frame[78] == FEATURE_DATA_DEFAULT[78] & 0x7F
    assert frame[82] == 0x80
    assert frame[83] == 0x00


def test_patch_style_clamps_mode_to_40() -> None:
    buf = feature_data_default()
    patch_style(buf, area=0x2A, mode=200, speed=1, brightness=10, color_selection=1)
    assert buf[0x2A] == 40


def test_build_single_area_frame_save_flag() -> None:
    frame = build_single_area_frame(area=0x2A, mode=1, r=0, g=255, b=0, save=True)
    assert frame[184] == 1
    frame_volatile = build_single_area_frame(area=0x2A, mode=1, r=0, g=255, b=0, save=False)
    assert frame_volatile[184] == 0


def test_area_offsets_aliases() -> None:
    """Spot-check the documented aliases."""
    assert AREA_OFFSETS["JPIPE3"] == AREA_OFFSETS["OnBoardLED1"] == 0x54
    assert AREA_OFFSETS["JAF1"] == AREA_OFFSETS["OnBoardLED5"] == 0x7C
    assert AREA_OFFSETS["JRGB2"] == AREA_OFFSETS["OnBoardLED10"] == 0xAE
