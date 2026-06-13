"""Unit tests for the support-DB decryptor and record parser.

Synthetic records exercise the per-class layout heuristics with fully
known data; the real captured fixtures (Task 0.2) verify rig facts.
"""
import pathlib

import pytest

from msi_bridge.mystic_light.sdk import support_db as db

FIX = pathlib.Path(__file__).parent.parent.parent / "fixtures"

# Synthetic decrypted text. Real records use these exact area layouts
# (style-list position differs M01/V01 vs T01) but we control the values.
SYNTH = "\r\n".join([
    "[SyncData]",
    # M01: style list at field 3, speed 3+2, brightness 5+4
    "M01|MS-7D93_1|MS-7D93_1|"
    "PCH,54+5E+68+72,64,13432C44411B1C154546A5A6A793949596C1C2C3C4C8222E,9,F,FF0000,3+2,5+4,+x"
    "|Audio Line,0B,64,13432C44411B1C154546A5A6A793949596C1C2C3C4C8222E,9,F,FF0000,3+2,5+4,+x",
    # V01: style list at field 3, no default-RGB field, speed 3+2, brightness 5+4
    "V01|10DE278251321462|10DE278251321462|RX TRIO,71,50,1342617063644562601B1C1E15,1,RGB,3+2,5+4,+136145;+136145",
    # T01: style list at field 1, default-RGB FF0000, speed 3+2, brightness 0+0
    "T01|CORSAIR VENGEANCE RGB PRO|CORSAIR VENGEANCE RGB PRO|CORSAIR VENGEANCE RGB PRO,13151B71437742C8,1,FF0000,3+2,0+0,+1371437742C8",
])


def test_decrypt_recipe_constant():
    # 232345599 -> 'DD94FFF' (the doc's key); the old tool's comment said
    # 'DD8127F' but the *code* format(232345599,'X') is correct.
    assert db.CRYPTO_KEY == "DD94FFF"


def test_enum_style_known_ids():
    assert db.ENUM_STYLE_NAMES[0x13] == "Off"
    assert db.ENUM_STYLE_NAMES[0x15] == "NoAnimation"
    assert db.ENUM_STYLE_NAMES[0x1B] == "Breathing"
    assert db.ENUM_STYLE_NAMES[0x43] == "Rainbow"
    assert db.ui_name(0x13) == "Disable"   # UI override
    assert db.ui_name(0x15) == "Static"    # UI override


def test_mainboard_areas_have_24_styles_static_at_index_7():
    sdb = db.SupportDb.from_text(SYNTH)
    areas = sdb.areas_for_device("M01", "MS-7D93_1")
    names = [a.display_name for a in areas]
    assert names == ["PCH", "Audio Line"]
    pch = areas[0]
    assert len(pch.supported_mode_ids) == 24
    assert pch.supported_mode_ids[0] == 0x13   # Off
    assert pch.supported_mode_ids[7] == 0x15   # NoAnimation / Static
    assert pch.static_mode_index == 7
    assert pch.max_speed == 3 and pch.speed_default == 2
    assert pch.max_bright == 5 and pch.brightness_default == 4


def test_gpu_area_13_styles_static_at_index_12():
    sdb = db.SupportDb.from_text(SYNTH)
    gpu = sdb.areas_for_device("V01", "10DE278251321462")[0]
    assert len(gpu.supported_mode_ids) == 13
    assert gpu.static_mode_index == 12
    assert gpu.max_speed == 3
    assert gpu.max_bright == 5


def test_ram_area_8_styles_static_at_index_1_no_brightness():
    sdb = db.SupportDb.from_text(SYNTH)
    ram = sdb.areas_for_device("T01", "CORSAIR VENGEANCE RGB PRO")[0]
    assert len(ram.supported_mode_ids) == 8
    assert ram.static_mode_index == 1
    assert ram.max_bright == 0          # '0+0' -> no brightness slider
    assert ram.default_rgb == (255, 0, 0)


def test_mode_index_for_accepts_enum_or_ui_name():
    sdb = db.SupportDb.from_text(SYNTH)
    pch = sdb.areas_for_device("M01", "MS-7D93_1")[0]
    assert pch.mode_index_for("NoAnimation") == 7
    assert pch.mode_index_for("static") == 7      # UI name, case-insensitive
    assert pch.mode_index_for("Breathing") == 5
    assert pch.mode_index_for("bogus") is None


def test_unknown_device_returns_empty():
    sdb = db.SupportDb.from_text(SYNTH)
    assert sdb.areas_for_device("M01", "NO-SUCH-BOARD") == []


# ---- real-fixture verification (skips if Task 0.2 not done) ----

@pytest.mark.skipif(not (FIX / "mlonline_record_ms7d93.txt").exists(),
                    reason="run Task 0.2 to capture real support-DB records")
def test_real_ms7d93_record_parses_five_areas():
    text = "[SyncData]\r\n" + (FIX / "mlonline_record_ms7d93.txt").read_text(encoding="utf-8")
    areas = db.SupportDb.from_text(text).areas_for_device("M01", "MS-7D93_1")
    assert [a.display_name for a in areas] == \
        ["PCH", "Audio Line", "JRGB1", "JARGB_V2_1", "JARGB_V2_2"]
    pch = areas[0]
    assert pch.supported_mode_ids[7] == 0x15   # Static, matches captured blob mode 7
    assert pch.max_speed >= 1 and pch.max_bright >= 1
