"""Unit tests for the SettingData parser/builder. The blob below is the
verbatim pre-Apply capture from the format doc (PCH = magenta)."""
import pytest

from msi_bridge.mystic_light.sdk import settingdata as sd

BLOB = (
    "M01,MS-7D93_1,PCH,T,7,255,0,255,F,2,5"
    "|M01,MS-7D93_1,Audio Line,T,0,0,186,0,F,2,5"
    "|M01,MS-7D93_1,JRGB1,T,0,0,186,0,F,2,5"
    "|M01,MS-7D93_1,JARGB_V2_1,T,0,0,186,0,F,2,5"
    "|M01,MS-7D93_1,JARGB_V2_2,T,0,0,186,0,F,2,5"
    "|V01,0,10DE278251321462,NVIDIA GeForce RTX 4070 Ti,F,12,255,0,0,F,2,4"
    "|T01,CORSAIR VENGEANCE RGB PRO,CORSAIR VENGEANCE RGB PRO,F,1,255,0,0,F,2,0"
)


def test_parse_roundtrip_is_byte_identical():
    assert sd.build(sd.parse(BLOB)) == BLOB


def test_parse_yields_seven_entries_with_correct_kinds():
    entries = sd.parse(BLOB)
    assert [e.kind for e in entries] == ["M", "M", "M", "M", "M", "V", "T"]


def test_mainboard_field_offsets():
    pch = sd.find(sd.parse(BLOB), "M01", "PCH")
    assert pch.match_key == "PCH"
    assert pch.mode == 7
    assert (pch.r, pch.g, pch.b) == (255, 0, 255)
    assert pch.rgb_mode == "F"
    assert pch.speed == 2
    assert pch.brightness == 5


def test_gpu_has_twelve_fields_and_shifted_offsets():
    gpu = sd.find(sd.parse(BLOB), "V01", "10DE278251321462")
    assert len(gpu.fields) == 12
    assert gpu.mode == 12          # field 5, not 4
    assert (gpu.r, gpu.g, gpu.b) == (255, 0, 0)   # fields 6/7/8
    assert gpu.brightness == 4     # field 11


def test_ram_matches_on_field_one():
    ram = sd.find(sd.parse(BLOB), "T01", "CORSAIR VENGEANCE RGB PRO")
    assert ram.mode == 1
    assert ram.brightness == 0


def test_set_rgb_and_mode_only_touch_target_entry():
    entries = sd.parse(BLOB)
    pch = sd.find(entries, "M01", "PCH")
    pch.set_mode(7)
    pch.set_rgb(0, 255, 0)
    out = sd.build(entries)
    # PCH changed; everything else byte-identical to the original.
    assert "M01,MS-7D93_1,PCH,T,7,0,255,0,F,2,5" in out
    assert "V01,0,10DE278251321462,NVIDIA GeForce RTX 4070 Ti,F,12,255,0,0,F,2,4" in out


def test_set_gpu_rgb_does_not_clobber_mode_field():
    # Regression for the Phase-1 GPU crash: writing RGB with 11-field
    # offsets clobbered the GPU mode int (field 5).
    entries = sd.parse(BLOB)
    gpu = sd.find(entries, "V01", "10DE278251321462")
    gpu.set_rgb(128, 0, 255)
    assert gpu.mode == 12          # mode int untouched
    assert (gpu.r, gpu.g, gpu.b) == (128, 0, 255)


def test_validate_rejects_wrong_field_count():
    bad = sd.DeviceEntry("V01,0,x,name,F,12,1,2,3,F,2".split(","))  # 11 fields, V wants 12
    with pytest.raises(ValueError, match="expected 12"):
        bad.validate()


def test_clamps_channel_to_byte():
    entries = sd.parse(BLOB)
    pch = sd.find(entries, "M01", "PCH")
    pch.set_rgb(300, -1, 256)
    assert (pch.r, pch.g, pch.b) == (300 & 0xFF, (-1) & 0xFF, 256 & 0xFF)
